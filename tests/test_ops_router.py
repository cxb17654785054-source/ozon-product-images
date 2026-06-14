from app.routers.ops import _redact_url_token


def test_redact_url_token_removes_sensitive_ozon_session_token():
    url = "https://seller.ozon.ru/app/analytics?__rr=2&token=secret-value"

    assert _redact_url_token(url) == "https://seller.ozon.ru/app/analytics?__rr=2&token=REDACTED"


def test_redact_url_token_leaves_urls_without_token_unchanged():
    url = "https://seller.ozon.ru/app/analytics"

    assert _redact_url_token(url) == url
