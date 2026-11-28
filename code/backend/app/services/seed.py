from sqlalchemy.orm import Session

from app.models import User
from app.services.auth import hash_password


def seed_initial_data(db: Session):
    """Seeds only the 4 demo RBAC accounts; clinical data comes exclusively from user uploads."""
    if db.query(User).count() == 0:
        demo_pass = hash_password("ilfa2026")
        demo_users = [
            User(
                email="admin@ilfa.ru",
                full_name="Елена Воронова",
                password_hash=demo_pass,
                role="admin",
                is_active=True,
            ),
            User(
                email="marketer@ilfa.ru",
                full_name="Анна Киселёва",
                password_hash=demo_pass,
                role="marketer",
                is_active=True,
            ),
            User(
                email="operator@ilfa.ru",
                full_name="Дмитрий Морозов",
                password_hash=demo_pass,
                role="operator",
                is_active=True,
            ),
            User(
                email="director@ilfa.ru",
                full_name="Михаил Ильин",
                password_hash=demo_pass,
                role="director",
                is_active=True,
            ),
        ]
        db.add_all(demo_users)
        db.commit()
