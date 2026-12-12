import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp(prefix="jobagent-test-")
os.environ["DATA_DIR"] = _tmp
os.environ["DISABLE_SCHEDULER"] = "1"
os.environ["USE_LLM"] = "false"
os.environ["SUBMIT_ENABLED"] = "false"
os.environ["UI_PASSWORD"] = ""
for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN"):
    os.environ[k] = ""

from app import db  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    db.DB_PATH.unlink(missing_ok=True)
    db.init()
    yield
