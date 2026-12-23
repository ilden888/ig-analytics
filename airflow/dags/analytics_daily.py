"""Ежедневная загрузка полного снимка, расчёт витрин через Cosmos и публикация в META."""

from datetime import timedelta

import logging

import pendulum
from airflow.sdk import Param, TriggerRule, dag, get_current_context, task
from airflow.sdk.exceptions import AirflowFailException
from cosmos import DbtTaskGroup, ExecutionConfig, ProfileConfig, ProjectConfig, RenderConfig
from cosmos.constants import ExecutionMode, InvocationMode, LoadMode, TestBehavior


@dag(
    dag_id="analytics_daily",
    schedule="0 0 * * *",
    start_date=pendulum.datetime(2025, 1, 1, tz="Europe/Moscow"),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=False,
    params={
        "data_through": Param(
            default=None,
            description="Явная граница полноты D7 в формате ISO YYYY-MM-DD; null — штатный расчёт",
            schema={"type": ["null", "string"]},
        ),
        "force_recalculate": Param(
            default=False,
            description="Пересчитать витрины даже при готовой публикации того же снимка",
            schema={"type": "boolean"},
        ),
    },
    default_args={"retries": 1, "retry_delay": timedelta(seconds=30)},
)
def analytics_daily():
    @task
    def prepare_schema():
        from analytics_mart.publication import MartStore, PipelineConfig, PublicationError
        from analytics_raw.storage import Store, connect

        try:
            with connect() as client:
                Store(client).prepare()
                MartStore(client, PipelineConfig.from_env()).prepare()
        except PublicationError as exc:
            raise AirflowFailException(str(exc)) from None

    @task
    def load_raw() -> int:
        from pathlib import Path

        from analytics_raw.loader import load
        from analytics_raw.snapshot import SnapshotError
        from analytics_raw.storage import Store, connect

        try:
            with connect() as client:
                return load(Store(client), Path("/opt/airflow/data"), get_current_context()["run_id"])
        except SnapshotError as exc:
            raise AirflowFailException(str(exc)) from None

    @task
    def verify_raw(batch_version: int) -> dict:
        from analytics_mart.publication import PublicationError
        from analytics_raw.storage import Store, connect

        with connect() as client:
            store = Store(client)
            try:
                counts = store.verify(batch_version)
                batch, _files = store.manifest()
            except PublicationError as exc:
                raise AirflowFailException(str(exc)) from None
        if batch is None or batch.version != batch_version:
            raise AirflowFailException("META не подтвердила пару batch_version и batch_id для RAW")
        logging.info(
            "RAW, версия %d, batch_id %s, всего %d строк, по источникам %s",
            batch.version,
            batch.id,
            sum(counts.values()),
            counts,
        )
        return {"batch_version": batch.version, "batch_id": batch.id}

    @task
    def resolve_params() -> dict:
        from analytics_mart.publication import extract_dag_params

        try:
            params = extract_dag_params(get_current_context())
        except ValueError as exc:
            raise AirflowFailException(str(exc)) from None
        logging.info(
            "Параметры расчёта: data_through=%s, params_mode=%s, force_recalculate=%s",
            params["data_through"],
            params["params_mode"],
            params["force_recalculate"],
        )
        return params

    @task.branch()
    def decide_publication(batch_info: dict, calc_params: dict) -> str:
        from analytics_mart.publication import (
            MartStore,
            PipelineConfig,
            PublicationError,
            evaluate_reuse,
        )
        from analytics_raw.storage import connect

        try:
            with connect() as client:
                reusable, reason = evaluate_reuse(
                    MartStore(client, PipelineConfig.from_env()), batch_info, calc_params
                )
        except PublicationError as exc:
            raise AirflowFailException(str(exc)) from None
        if reusable:
            logging.info("Подтверждённая публикация актуальна: %s", reason)
            return "confirm_reuse"
        logging.info("Требуется расчёт витрин: %s", reason)
        return "begin_calculation"

    @task
    def begin_calculation(batch_info: dict, calc_params: dict) -> dict:
        from analytics_mart.publication import (
            MartStore,
            PipelineConfig,
            PublicationError,
            start_calculation,
        )
        from analytics_raw.storage import connect

        context = get_current_context()
        try:
            with connect() as client:
                result = start_calculation(
                    MartStore(client, PipelineConfig.from_env()),
                    context["run_id"],
                    batch_info,
                    calc_params,
                )
        except PublicationError as exc:
            raise AirflowFailException(str(exc)) from None
        logging.info(
            "Начало расчёта: publication_id=%s, batch=%s:%s, params_mode=%s",
            result["publication_id"],
            batch_info["batch_version"],
            batch_info["batch_id"],
            calc_params["params_mode"],
        )
        return result

    project_config = ProjectConfig(
        dbt_project_path="/opt/airflow/dbt",
        install_dbt_deps=False,
    )
    profile_config = ProfileConfig(
        profile_name="player_analytics",
        target_name="dev",
        profiles_yml_filepath="/opt/airflow/dbt/profiles.yml",
    )
    execution_config = ExecutionConfig(
        execution_mode=ExecutionMode.LOCAL,
        invocation_mode=InvocationMode.SUBPROCESS,
        dbt_executable_path="/opt/dbt-venv/bin/dbt",
    )
    render_config = RenderConfig(
        load_method=LoadMode.DBT_LS,
        test_behavior=TestBehavior.AFTER_ALL,
        invocation_mode=InvocationMode.SUBPROCESS,
        dbt_executable_path="/opt/dbt-venv/bin/dbt",
        emit_datasets=False,
        enable_mock_profile=False,
    )
    operator_args = {
        "env": {
            "DBT_TARGET_PATH": (
                "/tmp/analytics-dbt/{{ run_id | replace('/', '_') }}/"
                "{{ ti.task_id | replace('.', '_') }}/try-{{ ti.try_number }}/target"
            ),
            "DBT_LOG_PATH": (
                "/tmp/analytics-dbt/{{ run_id | replace('/', '_') }}/"
                "{{ ti.task_id | replace('.', '_') }}/try-{{ ti.try_number }}/logs"
            ),
        },
        "vars": '{"data_through": {{ params.data_through | tojson }}}',
        "should_store_compiled_sql": False,
    }
    dbt_group = DbtTaskGroup(
        group_id="dbt",
        project_config=project_config,
        profile_config=profile_config,
        execution_config=execution_config,
        render_config=render_config,
        operator_args=operator_args,
    )

    @task
    def confirm_reuse(batch_info: dict, calc_params: dict) -> dict:
        from analytics_mart.publication import (
            MartStore,
            PipelineConfig,
            PublicationError,
            confirm_reuse as confirm_publication_reuse,
        )
        from analytics_raw.storage import connect

        context = get_current_context()
        try:
            with connect() as client:
                result = confirm_publication_reuse(
                    MartStore(client, PipelineConfig.from_env()),
                    context["run_id"],
                    batch_info,
                    calc_params,
                )
        except PublicationError as exc:
            raise AirflowFailException(str(exc)) from None
        logging.info(
            "Подтверждена готовая публикация без расчёта: publication_id=%s, batch=%s:%s",
            result["publication_id"],
            batch_info["batch_version"],
            batch_info["batch_id"],
        )
        return result

    @task
    def validate_and_publish(batch_info: dict, calc_params: dict) -> dict:
        from analytics_mart.publication import (
            ARTIFACT_ROOT,
            MartStore,
            PipelineConfig,
            PublicationError,
            validate_and_publish as validate_publication,
        )
        from analytics_raw.storage import connect

        context = get_current_context()
        try:
            with connect() as client:
                result = validate_publication(
                    MartStore(client, PipelineConfig.from_env()),
                    context["run_id"],
                    batch_info,
                    calc_params,
                    artifact_root=ARTIFACT_ROOT,
                )
        except PublicationError as exc:
            raise AirflowFailException(str(exc)) from None
        logging.info(
            "Публикация подтверждена: publication_id=%s, batch=%s:%s, params_mode=%s, "
            "проверено моделей=%d, проверок=%d",
            result["publication_id"],
            batch_info["batch_version"],
            batch_info["batch_id"],
            calc_params["params_mode"],
            result["models"],
            result["tests"],
        )
        return result

    @task(trigger_rule=TriggerRule.ONE_FAILED, retries=0)
    def record_failure(batch_info: dict, calc_params: dict) -> None:
        from analytics_mart.publication import (
            MartStore,
            PipelineConfig,
            record_calculation_failure,
        )
        from analytics_raw.storage import connect

        context = get_current_context()
        run_id = context["run_id"]
        if not batch_info or not calc_params:
            raise AirflowFailException("Публикация витрин не подтверждена: нет данных попытки")
        try:
            with connect() as client:
                result = record_calculation_failure(
                    MartStore(client, PipelineConfig.from_env()),
                    run_id,
                    batch_info,
                    calc_params,
                    error=(
                        "Расчёт или проверка витрин завершились ошибкой; "
                        "публикация не подтверждена"
                    ),
                )
        except Exception as exc:
            logging.error("Не удалось записать состояние failed: %s", type(exc).__name__)
            raise AirflowFailException(
                "Публикация витрин не подтверждена; диагностика не записана"
            ) from None
        logging.error(
            "Публикация витрин не подтверждена: publication_id=%s, состояние=%s",
            result["publication_id"],
            result["state"],
        )
        raise AirflowFailException("Публикация витрин не подтверждена: DAG завершён ошибкой")

    prepared = prepare_schema()
    loaded = load_raw()
    prepared >> loaded
    batch_info = verify_raw(loaded)
    params = resolve_params()
    batch_info >> params

    decision = decide_publication(batch_info, params)
    begin = begin_calculation(batch_info, params)
    confirm = confirm_reuse(batch_info, params)
    decision >> begin
    decision >> confirm

    begin >> dbt_group
    publish = validate_and_publish(batch_info, params)
    dbt_group >> publish

    failure = record_failure(batch_info, params)
    begin >> failure
    for dbt_task in dbt_group.iter_tasks():
        dbt_task >> failure
    publish >> failure


analytics_daily()
