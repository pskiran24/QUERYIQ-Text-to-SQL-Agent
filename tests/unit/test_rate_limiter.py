
import pytest
from fastapi import HTTPException

from backend.api import main as api_main


def test_rate_limit_allows_20_and_blocks_21st_request():

    # Start with a clean rate-limit window.
    api_main.request_timestamps.clear()

    try:
        # First 20 requests should be accepted.
        for _ in range(20):
            api_main.enforce_rate_limit()

        assert len(api_main.request_timestamps) == 20

        # The 21st request should be rejected.
        with pytest.raises(HTTPException) as exc_info:
            api_main.enforce_rate_limit()

        assert exc_info.value.status_code == 429
        assert "Retry-After" in exc_info.value.headers

    finally:
        # Avoid affecting other tests.
        api_main.request_timestamps.clear()
