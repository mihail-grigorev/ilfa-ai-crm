from sqlalchemy.orm import Session

from app.models import User
from app.services.auth import hash_password


def seed_initial_data(db: Session):
    """Seed the four demo accounts if they do not exist."""
    demo_pass = hash_password("ilfa2026")
    demo_users = [
        ("admin@ilfa.ru", "Елена Воронова", "admin"),
        ("marketer@ilfa.ru", "Мария Соколова", "marketer"),
        ("operator@ilfa.ru", "Дмитрий Морозов", "operator"),
        ("director@ilfa.ru", "Михаил Ильин", "director"),
    ]
    existing_emails = {row[0] for row in db.query(User.email).all()}
    added = False
    for email, full_name, role in demo_users:
        if email not in existing_emails:
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    password_hash=demo_pass,
                    role=role,
                    is_active=True,
                    is_verified=True,
                )
            )
            added = True
    if added:
        db.commit()
