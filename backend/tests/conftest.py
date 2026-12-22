import os

import httpx
import pytest

# Never touch the real system keychain from tests; keys fall back to the test database.
os.environ["JOB_TRACKER_DISABLE_KEYRING"] = "1"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests answer their own requests, so a real one is a mistake."""

    def refuse(_, request):
        raise httpx.ConnectError(f"A test tried to contact {request.url.host}", request=request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)
