import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_check_returns_200_ok():
    client = APIClient()
    response = client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.data["status"] == "ok"
    assert response.data["database"] is True


import logging  # noqa: E402

from django.db.utils import OperationalError  # noqa: E402


class _BrokenConnection:
    settings_dict = {"HOST": "db.example.test", "PORT": "5432", "NAME": "postgres"}

    def ensure_connection(self):
        raise OperationalError('connection to server at "db.example.test" failed: Connection refused')


@pytest.mark.django_db
def test_health_check_returns_503_and_logs_reason_when_database_unreachable(monkeypatch, caplog):
    monkeypatch.setattr("apps.common.views.connection", _BrokenConnection())
    client = APIClient()

    with caplog.at_level(logging.ERROR, logger="kathwada"):
        response = client.get("/api/v1/health/")

    assert response.status_code == 503
    assert response.data == {"status": "degraded", "database": False}
    # The real reason (and which host was tried) reaches the server log...
    assert "db.example.test" in caplog.text
    assert "Connection refused" in caplog.text
    assert "OperationalError" in caplog.text
    # ...but is never leaked to the unauthenticated caller.
    assert "Connection refused" not in response.content.decode()
