"""Test setup shared by every test.

The tests never touch the network, the database or the real .env. Anything that would is replaced by a small fake
inside the test that needs it.
"""
import pytest


@pytest.fixture(autouse=True)
def no_secrets_in_environment(monkeypatch):
    """A developer's real tokens must never reach a test, and a test must never depend on them."""
    for name in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "TYPE_SAFE_KEY", "TYPESAFE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
