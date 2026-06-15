# -*- coding: utf-8 -*-
"""Tests for Ozon Seller session manager login detection."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import json


class FakeWebSocket:
    """Fake WebSocket for testing CDP communication."""

    def __init__(self, responses: dict):
        self.responses = responses
        self.sent_messages = []
        self._call_count = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

    async def send(self, message: str):
        self.sent_messages.append(json.loads(message))

    async def recv(self):
        self._call_count += 1
        # Runtime.enable response
        if self._call_count == 1:
            return json.dumps({"id": 1, "result": {}})
        # Runtime.evaluate response - localStorage check failed
        if self._call_count == 2:
            return json.dumps({
                "id": 2,
                "result": {
                    "result": {
                        "value": {
                            "hasToken": False,
                            "hasCompanyId": False,
                            "hasUser": False,
                            "isLoggedIn": False,
                            "source": "localStorage",
                        }
                    }
                }
            })
        raise RuntimeError("Unexpected recv call")


class TestOzonSessionManagerFallbackDetection:
    """Test the fallback detection when localStorage check fails but page looks logged in."""

    @pytest.mark.asyncio
    async def test_session_detects_app_page_as_fallback_when_localstorage_fails(self):
        """RED test: When localStorage check fails but page is /app/ dashboard, should allow fallback."""
        from app.services.ozon_session_manager import OzonSessionManager

        manager = OzonSessionManager()
        manager.cdp_url = "http://localhost:9222"

        # Mock CDP pages - dashboard page with valid URL but localStorage will fail
        fake_dashboard_page = {
            "id": "page-123",
            "url": "https://seller.ozon.ru/app/dashboard/main",
            "title": "Ozon: Торговая площадка",
            "webSocketDebuggerUrl": "ws://localhost:9222/devtools/page/page-123",
        }

        with patch.object(manager, "_get_cdp_pages", new_callable=AsyncMock) as mock_pages:
            mock_pages.return_value = [fake_dashboard_page]

            with patch("app.services.ozon_session_manager.websockets.connect") as mock_ws:
                mock_ws.return_value = FakeWebSocket({})

                result = await manager.check_session()

        # Key assertions: fallback detection should mark as logged in
        assert result["has_page"] is True
        assert result["page_url"] == "https://seller.ozon.ru/app/dashboard/main"
        # The fallback should allow this to proceed
        assert result["is_logged_in"] is True
        assert result["needs_login"] is False
        assert "fallback" in result.get("reason", "").lower() or "app page" in result.get("message", "").lower()

    @pytest.mark.asyncio
    async def test_session_rejects_login_page_as_fallback(self):
        """Login pages should NOT be treated as logged in even with fallback."""
        from app.services.ozon_session_manager import OzonSessionManager

        manager = OzonSessionManager()
        manager.cdp_url = "http://localhost:9222"

        # Login page - should NOT be treated as logged in
        fake_login_page = {
            "id": "page-456",
            "url": "https://seller.ozon.ru/account/login",
            "title": "Ozon Seller - Login",
            "webSocketDebuggerUrl": "ws://localhost:9222/devtools/page/page-456",
        }

        with patch.object(manager, "_get_cdp_pages", new_callable=AsyncMock) as mock_pages:
            mock_pages.return_value = [fake_login_page]

            result = await manager.check_session()

        assert result["has_page"] is True
        assert result["is_logged_in"] is False
        assert result["needs_login"] is True

    @pytest.mark.asyncio
    async def test_session_rejects_signin_page_as_fallback(self):
        """Sign-in pages should NOT be treated as logged in."""
        from app.services.ozon_session_manager import OzonSessionManager

        manager = OzonSessionManager()
        manager.cdp_url = "http://localhost:9222"

        fake_signin_page = {
            "id": "page-789",
            "url": "https://seller.ozon.ru/signin",
            "title": "Sign In",
            "webSocketDebuggerUrl": "ws://localhost:9222/devtools/page/page-789",
        }

        with patch.object(manager, "_get_cdp_pages", new_callable=AsyncMock) as mock_pages:
            mock_pages.return_value = [fake_signin_page]

            result = await manager.check_session()

        assert result["has_page"] is True
        assert result["is_logged_in"] is False
        assert result["needs_login"] is True

    @pytest.mark.asyncio
    async def test_session_rejects_auth_page_as_fallback(self):
        """Auth pages should NOT be treated as logged in."""
        from app.services.ozon_session_manager import OzonSessionManager

        manager = OzonSessionManager()
        manager.cdp_url = "http://localhost:9222"

        fake_auth_page = {
            "id": "page-auth",
            "url": "https://seller.ozon.ru/auth/callback",
            "title": "Authenticating...",
            "webSocketDebuggerUrl": "ws://localhost:9222/devtools/page/page-auth",
        }

        with patch.object(manager, "_get_cdp_pages", new_callable=AsyncMock) as mock_pages:
            mock_pages.return_value = [fake_auth_page]

            result = await manager.check_session()

        assert result["has_page"] is True
        assert result["is_logged_in"] is False
        assert result["needs_login"] is True

    @pytest.mark.asyncio
    async def test_session_rejects_registration_page_as_fallback(self):
        """Registration pages should NOT be treated as logged in."""
        from app.services.ozon_session_manager import OzonSessionManager

        manager = OzonSessionManager()
        manager.cdp_url = "http://localhost:9222"

        fake_reg_page = {
            "id": "page-reg",
            "url": "https://seller.ozon.ru/registration",
            "title": "Register",
            "webSocketDebuggerUrl": "ws://localhost:9222/devtools/page/page-reg",
        }

        with patch.object(manager, "_get_cdp_pages", new_callable=AsyncMock) as mock_pages:
            mock_pages.return_value = [fake_reg_page]

            result = await manager.check_session()

        assert result["has_page"] is True
        assert result["is_logged_in"] is False
        assert result["needs_login"] is True

    @pytest.mark.asyncio
    async def test_session_accepts_analytics_app_page_as_fallback(self):
        """Analytics pages under /app/ should be treated as logged in via fallback."""
        from app.services.ozon_session_manager import OzonSessionManager

        manager = OzonSessionManager()
        manager.cdp_url = "http://localhost:9222"

        fake_analytics_page = {
            "id": "page-analytics",
            "url": "https://seller.ozon.ru/app/analytics/what-to-sell/all-queries",
            "title": "Ozon: Торговая площадка",
            "webSocketDebuggerUrl": "ws://localhost:9222/devtools/page/page-analytics",
        }

        with patch.object(manager, "_get_cdp_pages", new_callable=AsyncMock) as mock_pages:
            mock_pages.return_value = [fake_analytics_page]

            with patch("app.services.ozon_session_manager.websockets.connect") as mock_ws:
                mock_ws.return_value = FakeWebSocket({})

                result = await manager.check_session()

        assert result["has_page"] is True
        assert result["is_logged_in"] is True
        assert result["needs_login"] is False

    @pytest.mark.asyncio
    async def test_session_rejects_root_seller_page_without_app_path(self):
        """Root seller.ozon.ru without /app/ should NOT be treated as logged in."""
        from app.services.ozon_session_manager import OzonSessionManager

        manager = OzonSessionManager()
        manager.cdp_url = "http://localhost:9222"

        fake_root_page = {
            "id": "page-root",
            "url": "https://seller.ozon.ru/",
            "title": "Ozon Seller",
            "webSocketDebuggerUrl": "ws://localhost:9222/devtools/page/page-root",
        }

        with patch.object(manager, "_get_cdp_pages", new_callable=AsyncMock) as mock_pages:
            mock_pages.return_value = [fake_root_page]

            result = await manager.check_session()

        # Root page without /app/ should NOT be treated as logged in
        assert result["has_page"] is True
        assert result["is_logged_in"] is False
        assert result["needs_login"] is True

    @pytest.mark.asyncio
    async def test_session_uses_localStorage_when_available(self):
        """When localStorage has valid token, should use that instead of fallback."""
        from app.services.ozon_session_manager import OzonSessionManager

        manager = OzonSessionManager()
        manager.cdp_url = "http://localhost:9222"

        fake_dashboard_page = {
            "id": "page-valid",
            "url": "https://seller.ozon.ru/app/dashboard/main",
            "title": "Ozon: Торговая площадка",
            "webSocketDebuggerUrl": "ws://localhost:9222/devtools/page/page-valid",
        }

        class ValidTokenWebSocket(FakeWebSocket):
            async def recv(self):
                self._call_count += 1
                if self._call_count == 1:
                    return json.dumps({"id": 1, "result": {}})
                if self._call_count == 2:
                    # Valid localStorage token
                    return json.dumps({
                        "id": 2,
                        "result": {
                            "result": {
                                "value": {
                                    "hasToken": True,
                                    "hasCompanyId": True,
                                    "hasUser": True,
                                    "isLoggedIn": True,
                                    "source": "vuex",
                                }
                            }
                        }
                    })
                raise RuntimeError("Unexpected recv call")

        with patch.object(manager, "_get_cdp_pages", new_callable=AsyncMock) as mock_pages:
            mock_pages.return_value = [fake_dashboard_page]

            with patch("app.services.ozon_session_manager.websockets.connect") as mock_ws:
                mock_ws.return_value = ValidTokenWebSocket({})

                result = await manager.check_session()

        assert result["has_page"] is True
        assert result["is_logged_in"] is True
        assert result["needs_login"] is False
        # Should NOT use fallback reason when localStorage works
        assert "fallback" not in result.get("reason", "").lower()
