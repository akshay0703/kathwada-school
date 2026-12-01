from config.settings.base import _with_connect_timeout


def test_postgres_gets_connect_timeout():
    config = _with_connect_timeout({"ENGINE": "django.db.backends.postgresql", "NAME": "x"}, 10)
    assert config["OPTIONS"]["connect_timeout"] == 10


def test_sqlite_is_left_alone():
    config = _with_connect_timeout({"ENGINE": "django.db.backends.sqlite3", "NAME": "x"}, 10)
    assert "OPTIONS" not in config


def test_existing_options_and_explicit_timeout_are_preserved():
    config = _with_connect_timeout(
        {"ENGINE": "django.db.backends.postgresql", "OPTIONS": {"sslmode": "require", "connect_timeout": 3}}, 10
    )
    assert config["OPTIONS"] == {"sslmode": "require", "connect_timeout": 3}
