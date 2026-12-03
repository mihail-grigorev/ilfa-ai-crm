import os
from urllib.parse import quote

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
SQLALCHEMY_DATABASE_URI = (
    "postgresql+psycopg2://superset:"
    + quote(os.environ["BI_METADATA_PASSWORD"], safe="")
    + "@metadata/superset"
)
