import json
import logging
import time
from datetime import datetime
from uuid import UUID

from kafka import KafkaConsumer, KafkaProducer

from app.db.postgres import SessionLocal
from app.models import IngestJob, OfferPublication, VisitPublication
from app.services.etl import process_ingest_job
from app.services.raw_storage import read_upload


TOPIC = "visits.raw"
BROKER = "kafka:9092"


def publish_pending(producer):
    with SessionLocal.begin() as db:
        pending = (db.query(VisitPublication)
                   .filter(VisitPublication.published_at.is_(None))
                   .with_for_update(skip_locked=True).limit(10).all())
        for entry in pending:
            key = str(entry.job_id).encode("ascii")
            producer.send(TOPIC, key=key, value=key).get(timeout=15)
            entry.published_at = datetime.utcnow()


def publish_approved_offers(producer):
    with SessionLocal.begin() as db:
        pending = (
            db.query(OfferPublication)
            .filter(OfferPublication.published_at.is_(None))
            .order_by(OfferPublication.approved_at, OfferPublication.event_id)
            .with_for_update(skip_locked=True).limit(10).all()
        )
        for entry in pending:
            key = str(entry.offer_id).encode("ascii")
            message = json.dumps({
                "event_id": str(entry.event_id),
                "offer_id": str(entry.offer_id),
                "approved_at": entry.approved_at.isoformat() + "Z",
            }).encode("utf-8")
            producer.send("offers.approved", key=key, value=message).get(timeout=15)
            entry.published_at = datetime.utcnow()


def consume(record):
    job_id = UUID(record.value.decode("ascii"))
    with SessionLocal() as db:
        job = db.get(IngestJob, job_id)
        if job is None or job.status in ("completed", "failed"):
            return
        process_ingest_job(job_id, job.filename, read_upload(job_id), job.uploaded_by_email)


def main():
    producer = KafkaProducer(bootstrap_servers=BROKER, acks="all")
    consumer = KafkaConsumer(TOPIC, bootstrap_servers=BROKER, group_id="ilfa-speed",
                             auto_offset_reset="earliest", enable_auto_commit=False,
                             max_poll_records=1, max_poll_interval_ms=3600000)
    try:
        while True:
            publish_pending(producer)
            publish_approved_offers(producer)
            for records in consumer.poll(timeout_ms=300).values():
                for record in records:
                    consume(record)
                    consumer.commit()
    finally:
        consumer.close()
        producer.close(timeout=5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            main()
        except Exception:
            logging.exception("Ingestion worker restarting")
            time.sleep(3)
