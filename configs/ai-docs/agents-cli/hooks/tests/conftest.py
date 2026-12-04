import uuid
from pathlib import Path

import pytest


@pytest.fixture
def session_id():
    sid = f"pyhook-{uuid.uuid4().hex[:8]}"
    yield sid
    for path in Path("/tmp").glob(f"implement_{sid}*"):
        if path.is_dir() and not path.is_symlink():
            path.rmdir()
        else:
            path.unlink()
