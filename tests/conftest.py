"""Configure test isolation for Townlight Elections tests."""

import os
import tempfile
from pathlib import Path

import pytest

os.environ.pop("TOWNLIGHT_PROFILE_ROOT", None)
os.environ.pop("CIVICELECTIONS_WORKPAPER_DB_URL", None)
os.environ.pop("CIVICELECTIONS_STAFF_API_KEY", None)
os.environ.pop("CIVICELECTIONS_PUBLIC_AGENTS_ENABLED", None)
os.environ.pop("CIVICELECTIONS_AI_TRAINING_ALLOWED", None)
os.environ.pop("CIVICELECTIONS_DELEGATED_AGENTS_ENABLED", None)
os.environ.pop("CIVICELECTIONS_AGENT_RATE_LIMIT_PER_MINUTE", None)
os.environ["CIVICELECTIONS_AGENT_ACCESS_PATH"] = str(
    Path(tempfile.gettempdir())
    / "townlight-agent-access"
    / f"civicelections-test-{os.getpid()}.json"
)
os.environ["CIVICELECTIONS_TESTING"] = "1"

import civicelections.main as main_module


@pytest.fixture(autouse=True)
def _reset_public_rate_limiter():
    limiter = getattr(main_module.app.state, "public_rate_limiter", None)
    if limiter is not None:
        limiter.reset()
    yield
