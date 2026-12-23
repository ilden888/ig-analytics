FROM python:3.12.16-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501

WORKDIR /app

COPY requirements.txt /tmp/requirements.txt
RUN set -eux; \
    pip install --no-cache-dir --disable-pip-version-check -r /tmp/requirements.txt; \
    pip check; \
    rm -f /tmp/requirements.txt; \
    groupadd --gid 10001 dashboard; \
    useradd --uid 10001 --gid dashboard --create-home --shell /usr/sbin/nologin dashboard

COPY --chown=dashboard:dashboard .streamlit/config.toml /app/.streamlit/config.toml
COPY --chown=dashboard:dashboard app.py /app/app.py
COPY --chown=dashboard:dashboard analytics_dashboard /app/analytics_dashboard

USER dashboard
EXPOSE 8501

HEALTHCHECK --interval=5s --timeout=4s --start-period=15s --retries=20 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=2)"

CMD ["streamlit", "run", "/app/app.py"]
