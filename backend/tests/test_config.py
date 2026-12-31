import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.limits import TokenBuckets


@pytest.mark.parametrize(
    "options",
    [
        {"allowed_origins": ["*"]},
        {"allowed_origins": ["https://example.org/"]},
        {"allowed_origins": ["http://example.org:90000"]},
        {"allowed_origins": ["http://name@example.org"]},
        {"allowed_hosts": ["*.example.org"]},
        {"allowed_hosts": []},
        {"allowed_hosts": ["example.org:80"]},
        {"environment": "production"},
        {"requests_per_minute": 0},
        {"health_per_minute": 0},
        {"max_clients": 0},
        {"max_body_bytes": -1},
        {"body_timeout_seconds": 0},
        {"log_level": "DEBUG"},
        {"jwt_secret": "too-short"},
        {"jwt_secret": " " * 50},
        {
            "environment": "production",
            "allowed_origins": ["https://example.org"],
            "jwt_secret": None,
        },
        {"access_minutes": 0},
    ],
)
def test_reject_invalid_config(options):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **options)


def test_environment_precedence(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text(
        'DOCUMIND_REQUESTS_PER_MINUTE=33\nDOCUMIND_ALLOWED_HOSTS=["api.example.org"]\n'
    )
    monkeypatch.setenv("DOCUMIND_REQUESTS_PER_MINUTE", "44")
    config = Settings(_env_file=path)
    assert config.requests_per_minute == 44
    assert config.allowed_hosts == ("api.example.org",)
    with pytest.raises(ValidationError):
        config.max_clients = 0


def test_refill_and_bounded_memory():
    now = 0
    budget = TokenBuckets(2, 1, clock=lambda: now)
    assert budget.admit("a") == (1, 0)
    assert budget.admit("a") == (0, 0)
    assert budget.admit("a") == (0, 30)
    now = 23
    assert budget.admit("a") == (0, 7)
    now = 30
    assert budget.admit("a") == (0, 0)
    assert budget.admit("b") == (0, 60)
    now = 91
    assert budget.admit("b") == (1, 0)
    assert list(budget.clients) == ["b"]
