import os
import uuid
from pathlib import Path

import pytest

TEST_DB = Path(__file__).resolve().parent / "pytest_offmarket.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"


@pytest.fixture(scope="session", autouse=True)
def _db_setup():
    if TEST_DB.exists():
        TEST_DB.unlink()
    from app.database import Base, SessionLocal, engine
    from app.main import app  # noqa: F401
    from app.services import runtime_settings

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        from app.auth import hash_password
        from app.models import User

        admin = User(
            id=str(uuid.uuid4()),
            name="Test Admin",
            email="testadmin@offmarketstream.com",
            hashed_password=hash_password("Admin@123!"),
            role="admin",
            status="Active",
        )
        inactive = User(
            id=str(uuid.uuid4()),
            name="Inactive",
            email="inactive@test.com",
            hashed_password=hash_password("pass123"),
            role="investor",
            status="Inactive",
        )
        db.add(admin)
        db.add(inactive)
        db.commit()
        runtime_settings.ensure_seeded(db)
        runtime_settings.load(db)
    finally:
        db.close()
    yield
    if TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.main import app

    return TestClient(app)