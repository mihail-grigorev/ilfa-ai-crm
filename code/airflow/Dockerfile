FROM apache/airflow:3.1.8-python3.11

USER root
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*

USER airflow
COPY backend/requirements.txt /tmp/crm-requirements.txt
RUN python -m venv /home/airflow/crm-venv \
    && /home/airflow/crm-venv/bin/pip install --no-cache-dir -r /tmp/crm-requirements.txt pyspark==3.5.8

RUN mkdir -p /opt/airflow/state
COPY backend/app /opt/airflow/crm/app
COPY airflow/dags /opt/airflow/dags
ENV PYTHONPATH=/opt/airflow/crm SPARK_LOCAL_IP=127.0.0.1
