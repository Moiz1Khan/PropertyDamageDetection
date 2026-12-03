from app.password_policy import validate_password


def test_validate_password_accepts_strong():
    validate_password("Demo@123!")


def test_validate_password_rejects_weak():
    import pytest

    with pytest.raises(ValueError):
        validate_password("short1")