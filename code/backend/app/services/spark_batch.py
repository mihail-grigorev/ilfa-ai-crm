import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from pyspark.sql import SparkSession, functions as F

from app.db.postgres import SessionLocal
from app.services.etl import run_batch_recalculate
from app.services.raw_storage import BUCKET, ensure_bucket


def aggregate_visits(spark, visits):
    rows = [(pid, day, total) for _, pid, day, _, _, _, total in visits]
    snapshot = spark.createDataFrame(rows, "patient_id string, visit_date date, total decimal(12,2)")
    client = ensure_bucket()
    with TemporaryDirectory() as directory:
        root = Path(directory)
        snapshot.coalesce(1).write.parquet(str(root / "write"))
        parquet = next((root / "write").glob("part-*.parquet"))
        object_name = f"batch-staging/{uuid4()}.parquet"
        client.fput_object(BUCKET, object_name, str(parquet))
        try:
            staged = root / "snapshot.parquet"
            client.fget_object(BUCKET, object_name, str(staged))
            grouped = spark.read.parquet(str(staged)).groupBy("patient_id").agg(
                F.min("visit_date").alias("first_date"),
                F.max("visit_date").alias("last_date"),
                F.count("*").alias("visits"),
                F.sum("total").alias("ltv"),
            )
            patients = {
                row.patient_id: {
                    "first_date": row.first_date,
                    "last_date": row.last_date,
                    "visits": row.visits,
                    "ltv": float(row.ltv),
                }
                for row in grouped.toLocalIterator()
            }
        finally:
            client.remove_object(BUCKET, object_name)
    return max(agg["last_date"] for agg in patients.values()), patients


def main():
    spark = (SparkSession.builder.master("local[2]").appName("Ilfa nightly RFM and LTV")
             .config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "4").getOrCreate())
    try:
        with SessionLocal() as db:
            result = run_batch_recalculate(db, aggregate=lambda visits: aggregate_visits(spark, visits))
        logging.warning("%s", result["message"])
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
