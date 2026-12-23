ARG AIRFLOW_VERSION=3.4.1
FROM apache/airflow:${AIRFLOW_VERSION}-python3.12

ARG AIRFLOW_VERSION=3.4.1
ARG PYTHON_MAJOR_MINOR=3.12

USER root

COPY requirements-dbt.txt /tmp/requirements-dbt.txt
RUN set -eux; \
    python3 -m venv /opt/dbt-venv; \
    /opt/dbt-venv/bin/pip install --no-cache-dir --disable-pip-version-check -r /tmp/requirements-dbt.txt; \
    /opt/dbt-venv/bin/pip check; \
    ln -s /opt/dbt-venv/bin/dbt /usr/local/bin/dbt; \
    chmod -R a+rX /opt/dbt-venv; \
    rm -f /tmp/requirements-dbt.txt

USER airflow

COPY --chown=airflow:root requirements.txt /tmp/requirements-airflow.txt
RUN set -eux; \
    CONSTRAINT_URL="https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_MAJOR_MINOR}.txt"; \
    curl -fsSL "${CONSTRAINT_URL}" -o /tmp/constraints.txt; \
    pip install --no-cache-dir --disable-pip-version-check --constraint /tmp/constraints.txt -r /tmp/requirements-airflow.txt; \
    rm -f /tmp/constraints.txt /tmp/requirements-airflow.txt; \
    python -c "import airflow, importlib.metadata as m; assert airflow.__version__ == '${AIRFLOW_VERSION}', airflow.__version__; assert m.version('astronomer-cosmos') == '1.16.1'"; \
    pip check

COPY --chown=airflow:root healthcheck.py /opt/airflow/healthcheck.py
