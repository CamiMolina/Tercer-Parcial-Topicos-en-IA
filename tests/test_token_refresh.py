import time
from pathlib import Path
from unittest.mock import MagicMock
import time
from pathlib import Path
from unittest.mock import MagicMock

import client_example as ce


def test_refresh_token_writes_new_token(tmp_path):
    token_path = tmp_path / "spotify_token.json"
    # expired token
    expired = {
        "access_token": "old_at",
        "refresh_token": "r1",
        "expires_at": time.time() - 100,
    }
    token_path.write_text(ce.json.dumps(expired))

    # fake oauth with refresh_access_token
    fake_oauth = MagicMock()
    new = {"access_token": "new_at", "refresh_token": "r1", "expires_at": time.time() + 3600}
    fake_oauth.refresh_access_token.return_value = new

    updated = ce.refresh_token_if_needed(token_path, fake_oauth)
    assert updated["access_token"] == "new_at"

    # file updated
    saved = ce.load_token_info(token_path)
    assert saved["access_token"] == "new_at"


def test_no_refresh_when_not_expired(tmp_path):
    token_path = tmp_path / "spotify_token.json"
    fresh = {"access_token": "ok_at", "refresh_token": "r1", "expires_at": time.time() + 3600}
    token_path.write_text(ce.json.dumps(fresh))

    # oauth should not be called; use a fake one that would raise if called
    class BadOAuth:
        def refresh_access_token(self, rt):
            raise RuntimeError("should not refresh")

    res = ce.refresh_token_if_needed(token_path, BadOAuth())
    assert res["access_token"] == "ok_at"