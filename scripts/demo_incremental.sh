#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
project="player-analytics-demo-$(basename "$work" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9')"
compose=(docker compose --env-file /dev/null -p "$project" -f "$work/docker-compose.yml" -f "$work/ports.yml")
cleanup() {
  "${compose[@]}" down -v --timeout 15 >&2 || return
  for directory in airflow clickhouse dashboard dbt data; do
    find "$work/$directory" -depth -delete
  done
  unlink "$work/docker-compose.yml"
  unlink "$work/ports.yml"
  rmdir "$work"
}
unset DBT_RAW_DATABASE DBT_TARGET_SCHEMA
cp docker-compose.yml "$work/"
cp -R airflow clickhouse dashboard dbt data "$work/"
cat > "$work/ports.yml" <<'YAML'
services:
  clickhouse:
    ports: !override ["127.0.0.1::8123"]
  airflow-apiserver:
    ports: !override ["127.0.0.1::8080"]
  dashboard:
    ports: !override ["127.0.0.1::8501"]
YAML
"${compose[@]}" config --quiet
trap cleanup EXIT
snapshot() {
  docker run --rm --network none --user "$(id -u):$(id -g)" -i \
    -v "$PWD/data:/source:ro" -v "$work/data:/snapshot" \
    python:3.12.16-slim-bookworm python - "$1" <<'PY'
import csv
import shutil
import sys
from pathlib import Path
day = sys.argv[1]
for name, column in {
    "deposits": "deposit_date", "withdrawals": "withdrawal_date",
    "bets": "game_date", "currency_rates": "currency_date",
}.items():
    source = Path("/source") / f"{name}.csv"
    destination = Path("/snapshot") / source.name
    if day == "full":
        shutil.copyfile(source, destination)
        continue
    with source.open(newline="") as src, destination.open("w", newline="") as dst:
        reader = csv.DictReader(src)
        writer = csv.DictWriter(dst, fieldnames=reader.fieldnames)
        writer.writeheader()
        writer.writerows(row for row in reader if row[column] <= day)
PY
}
sql() {
  "${compose[@]}" exec -T clickhouse sh -c 'clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --query "$1"' sh "$1"
}
pg() {
  "${compose[@]}" exec -T postgres psql -U airflow -d airflow -AtX -v ON_ERROR_STOP=1 -c "$1"
}
snapshot 2025-12-09
"${compose[@]}" up --build -d
printf 'snapshot\trun_id\tversion\tinserted actual/expected\tevents actual/expected\tcohort\tmart rows\tpublication\n'
previous=
for step in 0 1 2 3 4; do
  case $step in
    0) day=2025-12-09; expected=12321; events=9921; cohort=5:1:0; marts=1008 ;;
    1) day=2025-12-10; expected=15; events=9932; cohort=5:2:0; marts=1008 ;;
    2) day=2025-12-11; expected=14; events=9942; cohort=5:2:1; marts=1008 ;;
    3) day=repeat; expected=0; events=9942; cohort=5:2:1; marts=1008 ;;
    4) day=full; expected=213; events=10075; cohort=5:2:1; marts=1009 ;;
  esac
  if [[ $step == 0 ]]; then
    for _ in {1..120}; do
      run=$(pg "SELECT run_id FROM dag_run WHERE dag_id='analytics_daily' AND run_type='scheduled' ORDER BY id LIMIT 1")
      [[ -z "$run" ]] || break
      sleep 2
    done
    [[ -n "$run" ]]
  else
    [[ $day == repeat ]] || snapshot "$day"
    run="manual__demo_$step"
    "${compose[@]}" exec -T airflow-scheduler airflow dags trigger analytics_daily --run-id "$run" >&2
  fi
  [[ $run =~ ^[A-Za-z0-9_.:+-]+$ ]]
  for _ in {1..150}; do
    state=$(pg "SELECT state FROM dag_run WHERE dag_id='analytics_daily' AND run_id='$run'")
    [[ $state != failed ]] || { echo "Failed: $run" >&2; exit 1; }
    [[ $state != success ]] || break
    sleep 2
  done
  [[ $state == success ]]
  read -r version added < <(sql "SELECT batch_version, inserted_rows FROM meta.load_log WHERE source='' AND run_id='$run' AND status IN ('raw_ready','checked')")
  read -r publication status < <(sql "SELECT publication_id,state FROM meta.mart_run_log WHERE run_id='$run' ORDER BY event_no DESC LIMIT 1")
  ready=$(sql "SELECT publication_id FROM meta.mart_status WHERE state='ready' AND is_readable=1")
  actual_events=$(sql "SELECT (SELECT count() FROM raw.current_deposits)+(SELECT count() FROM raw.current_withdrawals)+(SELECT count() FROM raw.current_bets)")
  actual_cohort=$(sql "SELECT concat(toString(registrations),':',toString(depositors),':',toString(depositors_with_bet)) FROM mart.mart_conversion_daily WHERE registration_date='2025-11-19'")
  actual_marts=$(sql "SELECT sum(total_rows) FROM system.tables WHERE database='mart' AND startsWith(name,'mart_')")
  printf '%s\t%s\t%s\t%s/%s\t%s/%s\t%s\t%s\t%s %s\n' "$day" "$run" "$version" "$added" "$expected" "$actual_events" "$events" "$actual_cohort" "$actual_marts" "$status" "$publication"
  [[ $added == "$expected" && $actual_events == "$events" && $actual_cohort == "$cohort" && $actual_marts == "$marts" && $ready == "$publication" ]]
  if [[ $day == repeat ]]; then
    [[ $status == confirmed && $publication == "$previous" ]]
    [[ $(pg "SELECT count(*) FROM task_instance WHERE dag_id='analytics_daily' AND run_id='$run' AND task_id LIKE 'dbt.%' AND state='success'") == 0 ]]
  else
    [[ $status == ready && $publication != "$previous" ]]
  fi
  previous=$publication
done
