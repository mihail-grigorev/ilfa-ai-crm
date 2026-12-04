import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("POSTGRES_PASSWORD", "test_pg")
os.environ.setdefault("CLICKHOUSE_PASSWORD", "test_ch")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_at_least_32_chars_long")
os.environ.setdefault("PII_HASH_SALT", "test_pii_salt_at_least_16_chars")

from app.db.postgres import Base, get_db
from app.models import PendingRegistration, User
from app.routers import auth


class RegistrationTests(unittest.TestCase):
    email = "pending-registration@example.com"
    password = "registration-test-password"

    def setUp(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.session = sessionmaker(bind=engine)
        app = FastAPI()
        app.include_router(auth.router)

        def test_db():
            with self.session() as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        self.client = self.enterContext(TestClient(app))
        self.mail = self.enterContext(patch.object(auth, "send_registration_code_email", new_callable=AsyncMock))

    def register(self):
        return self.client.post("/auth/register", json={
            "email": self.email,
            "password": self.password,
            "full_name": "Test Registration",
        })

    def verify(self, code):
        return self.client.post("/auth/verify-email", json={"email": self.email, "code": code})

    def test_account_is_created_only_after_correct_code(self):
        self.assertEqual(self.register().status_code, 201)
        code = self.mail.await_args.args[2]
        incorrect = "000000" if code != "000000" else "111111"
        self.assertEqual(self.verify(incorrect).status_code, 400)
        with self.session() as db:
            self.assertIsNotNone(db.get(PendingRegistration, self.email))
            self.assertEqual(db.query(User).count(), 0)

        response = self.verify(code)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["role"], "operator")
        with self.session() as db:
            self.assertIsNone(db.get(PendingRegistration, self.email))
            self.assertTrue(db.query(User).one().is_verified)
        self.assertEqual(self.verify(code).status_code, 409)

    def test_expired_registration_does_not_create_an_account(self):
        self.assertEqual(self.register().status_code, 201)
        code = self.mail.await_args.args[2]
        with self.session.begin() as db:
            db.get(PendingRegistration, self.email).expires_at = datetime.utcnow() - timedelta(seconds=1)

        self.assertEqual(self.verify(code).status_code, 400)
        with self.session() as db:
            self.assertIsNone(db.get(PendingRegistration, self.email))
            self.assertEqual(db.query(User).count(), 0)
        self.assertEqual(self.register().status_code, 201)

    def test_delivery_failure_leaves_no_account_or_registration(self):
        self.mail.side_effect = OSError("SMTP unavailable")
        self.assertEqual(self.register().status_code, 502)
        with self.session() as db:
            self.assertEqual(db.query(User).count(), 0)
            self.assertIsNone(db.get(PendingRegistration, self.email))
        self.mail.side_effect = None
        self.assertEqual(self.register().status_code, 201)

    def test_resending_replaces_code_without_creating_an_account(self):
        with patch.object(auth, "generate_6digit_code", side_effect=["123456", "234567"]):
            self.assertEqual(self.register().status_code, 201)
            with self.session.begin() as db:
                pending = db.get(PendingRegistration, self.email)
                pending.code_sent_at = datetime.utcnow() - timedelta(minutes=2)

            sent = self.client.post("/auth/resend-code", json={"email": self.email})
            self.assertEqual(sent.status_code, 200)
        self.assertEqual(self.verify("123456").status_code, 400)
        with self.session() as db:
            self.assertEqual(db.query(User).count(), 0)
        self.assertEqual(self.verify("234567").status_code, 200)
