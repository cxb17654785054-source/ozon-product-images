from app.config import Settings


def test_chrome_cdp_auto_start_is_opt_in_by_default():
    settings = Settings(_env_file=None)

    assert settings.auto_start_chrome_cdp is False
