"""Pure validation tests (no FastAPI app import)."""

from app.services.runtime_settings import SCHEMA, defaults_dict, validate_value


def test_defaults_cover_schema():
    d = defaults_dict()
    assert set(d.keys()) == set(SCHEMA.keys())


def test_mao_pct_bounds():
    assert validate_value("mao_arv_rule_pct", 0.7) == 0.7
    try:
        validate_value("mao_arv_rule_pct", 1.5)
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_wholesale_non_negative():
    assert validate_value("wholesale_fee", 0) == 0.0