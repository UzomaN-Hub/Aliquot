"""Security headers on every API response (decision 062)."""

from fastapi.testclient import TestClient


def test_every_response_carries_the_security_headers(client: TestClient) -> None:
    for response in (client.get("/health"), client.get("/v1/labs/no-such-lab/branding")):
        headers = response.headers
        assert headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert headers["referrer-policy"] == "no-referrer"
        assert headers["cache-control"] == "no-store"
        assert "strict-transport-security" not in headers  # tests run over plain HTTP


def test_an_endpoints_own_cache_rule_wins_and_https_adds_hsts() -> None:
    """Public pictures say how long they may be cached; the default never overrides it.
    Behind HTTPS (staging, production) browsers are also told to use only HTTPS."""
    from fastapi import FastAPI, Response

    from app.core.security_headers import SecurityHeaders

    app = FastAPI()

    @app.get("/picture")
    def picture() -> Response:
        return Response(b"x", headers={"Cache-Control": "public, max-age=86400"})

    app.add_middleware(SecurityHeaders, https=True)
    headers = TestClient(app).get("/picture").headers
    assert headers["cache-control"] == "public, max-age=86400"
    assert headers["strict-transport-security"].startswith("max-age=")
    assert headers["x-frame-options"] == "DENY"
