import time
from unittest.mock import patch, MagicMock

import tools


def test_ensure_user_access_token_refreshes_when_expired():
    # create token_info that is already expired
    expired_ts = int(time.time()) - 10
    token_info = {
        "access_token": "old_token",
        "refresh_token": "refresh_xyz",
        "expires_at": expired_ts,
    }

    # prepare a fake SpotifyOAuth instance that returns a new token
    fake_oauth = MagicMock()
    fake_oauth.refresh_access_token.return_value = {
        "access_token": "new_token",
        "expires_at": int(time.time()) + 3600,
        "refresh_token": "new_refresh",
    }

    with patch("tools.configure_spotify_oauth", return_value=fake_oauth) as cfg:
        token = tools._ensure_user_access_token(token_info)

    # refresh_access_token should have been called with the stored refresh token
    fake_oauth.refresh_access_token.assert_called_once_with("refresh_xyz")
    assert token == "new_token"


def test_ensure_user_access_token_accepts_raw_string():
    # If a raw access token string is provided, it should be returned unchanged
    raw = "just_a_token_string"
    assert tools._ensure_user_access_token(raw) == raw
