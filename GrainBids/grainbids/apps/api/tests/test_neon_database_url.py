from app.db.session import normalize_database_url


def test_neon_pooled_url_gets_driver_and_ssl():
    url = "postgresql://u:p@ep-x-pooler.us-east-2.aws.neon.tech/db?sslmode=require"
    assert normalize_database_url(url).startswith("postgresql+psycopg://")
    assert normalize_database_url(url).count("sslmode=") == 1


def test_neon_url_without_sslmode_gets_require():
    out = normalize_database_url("postgres://u:p@ep-x.aws.neon.tech/db")
    assert out.endswith("?sslmode=require")


def test_non_neon_unchanged_besides_driver():
    assert normalize_database_url("postgresql://u:p@localhost/db") == (
        "postgresql+psycopg://u:p@localhost/db"
    )
    assert normalize_database_url("sqlite:///x.db") == "sqlite:///x.db"
