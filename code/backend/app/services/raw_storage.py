import io
import os

from minio import Minio
from minio.error import S3Error


BUCKET = "ilfa-raw"


def storage():
    return Minio("minio:9000", access_key=os.environ["MINIO_ROOT_USER"],
                 secret_key=os.environ["MINIO_ROOT_PASSWORD"], secure=False)


def ensure_bucket():
    client = storage()
    if not client.bucket_exists(BUCKET):
        try:
            client.make_bucket(BUCKET)
        except S3Error as exc:
            if exc.code != "BucketAlreadyOwnedByYou":
                raise
    return client


def store_upload(job_id, payload):
    ensure_bucket().put_object(BUCKET, str(job_id), io.BytesIO(payload), len(payload))


def read_upload(job_id):
    response = storage().get_object(BUCKET, str(job_id))
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()
