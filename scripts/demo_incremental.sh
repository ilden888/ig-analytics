#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
wait_run_timeout="${DEMO_WAIT_RUN_TIMEOUT:-600}"
wait_dag_timeout="${DEMO_WAIT_DAG_TIMEOUT:-900}"
for entry in "DEMO_WAIT_RUN_TIMEOUT=$wait_run_timeout" "DEMO_WAIT_DAG_TIMEOUT=$wait_dag_timeout"; do
  name="${entry%%=*}"
  value="${entry#*=}"
  if [[ ! "$value" =~ ^[1-9][0-9]*$ ]]; then
    echo "$name должен быть положительным целым числом секунд" >&2
    exit 2
  fi
done
work=$(mktemp -d)
project="player-analytics-demo-$(basename "$work" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9')"
compose=(docker compose --env-file /dev/null -p "$project" -f "$work/docker-compose.yml" -f "$work/ports.yml")
cleanup() {
  "${compose[@]}" down -v --timeout 15 >&2 || true
  for directory in airflow clickhouse dashboard dbt data; do
    if [[ -e "$work/$directory" ]]; then
      find "$work/$directory" -depth -delete || true
    fi
  done
  rm -f "$work/docker-compose.yml" "$work/ports.yml"
  rmdir "$work" 2>/dev/null || true
}
trap cleanup EXIT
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
diagnose() {
  local step="$1" run_id="$2" state="$3" reason="$4" tasks
  echo "Демо: шаг $step, run_id=${run_id:-<нет>}, последнее состояние=${state:-<нет>}: $reason" >&2
  if [[ -n "$run_id" && "$run_id" =~ ^[A-Za-z0-9_.:+-]+$ ]]; then
    tasks=$(pg "SELECT task_id || ' state=' || state || ' try=' || try_number FROM task_instance WHERE dag_id='analytics_daily' AND run_id='$run_id' AND state NOT IN ('success','skipped') ORDER BY CASE state WHEN 'failed' THEN 0 WHEN 'up_for_retry' THEN 1 ELSE 2 END, end_date NULLS LAST, task_id LIMIT 5" 2>/dev/null || true)
    if [[ -n "$tasks" ]]; then
      echo "Первые проблемные задачи:" >&2
      sed 's/^/  /' <<<"$tasks" >&2
    else
      echo "Проблемных задач не найдено (возможно, задача ещё выполняется)." >&2
    fi
  fi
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
    run=
    deadline=$((SECONDS + wait_run_timeout))
    while (( SECONDS < deadline )); do
      run=$(pg "SELECT run_id FROM dag_run WHERE dag_id='analytics_daily' AND run_type='scheduled' ORDER BY id LIMIT 1" 2>/dev/null || true)
      [[ -z "$run" ]] || break
      sleep 2
    done
    if [[ -z "$run" ]]; then
      diagnose "$step" "" "not_found" "плановый запуск не появился за ${wait_run_timeout} с"
      exit 1
    fi
  else
    [[ $day == repeat ]] || snapshot "$day"
    run="manual__demo_$step"
    "${compose[@]}" exec -T airflow-scheduler airflow dags trigger analytics_daily --run-id "$run" >&2
  fi
  [[ $run =~ ^[A-Za-z0-9_.:+-]+$ ]]
  state=
  deadline=$((SECONDS + wait_dag_timeout))
  while (( SECONDS < deadline )); do
    state=$(pg "SELECT state FROM dag_run WHERE dag_id='analytics_daily' AND run_id='$run'" 2>/dev/null || true)
    if [[ $state == failed ]]; then
      diagnose "$step" "$run" "$state" "DAG завершился ошибкой"
      exit 1
    fi
    [[ $state != success ]] || break
    sleep 2
  done
  if [[ $state != success ]]; then
    diagnose "$step" "$run" "${state:-unknown}" "тайм-аут ожидания завершения за ${wait_dag_timeout} с"
    exit 1
  fi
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
