from app.config import Settings, production_problems


def test_test_settings_are_not_production_ready():
    s = Settings(_env_file=None, secret_key="change-me-in-production", admin_password="adforge-admin", public_base_url="")
    assert len(production_problems(s)) == 3


def test_real_settings_pass():
    s = Settings(_env_file=None, secret_key="x" * 40, admin_password="a-long-real-password",
                 public_base_url="https://ads.example.com")
    assert production_problems(s) == []


def test_short_secret_and_http_address_are_refused():
    s = Settings(_env_file=None, secret_key="short", admin_password="a-long-real-password",
                 public_base_url="http://ads.example.com")
    problems = production_problems(s)
    assert any("SECRET_KEY" in p for p in problems) and any("PUBLIC_BASE_URL" in p for p in problems)
