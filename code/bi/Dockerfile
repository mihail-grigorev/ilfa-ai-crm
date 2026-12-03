FROM apache/superset:6.0.0
USER root
RUN /app/.venv/bin/python -m ensurepip \
    && /app/.venv/bin/python -m pip install --no-cache-dir clickhouse-connect==0.8.12 psycopg2-binary==2.9.10
COPY superset_config.py bootstrap.py /app/
USER superset
