from fastapi.testclient import TestClient
from unittest.mock import patch
import api

client = TestClient(api.app)


def test_generate_playlist_returns_uris():
    fake_sug = (
        "1. Song A - Artist A\n"
        "2. Song B - Artist B\n"
        "3. Song C - Artist C\n"
        "4. Song D - Artist D\n"
        "5. Song E - Artist E"
    )
    fake_tracks = [
        {"name": "Song A", "artists": ["Artist A"], "uri": "spotify:track:1", "spotify_url": "u1"},
        {"name": "Song B", "artists": ["Artist B"], "uri": "spotify:track:2", "spotify_url": "u2"},
        {"name": "Song C", "artists": ["Artist C"], "uri": "spotify:track:3", "spotify_url": "u3"},
        {"name": "Song D", "artists": ["Artist D"], "uri": "spotify:track:4", "spotify_url": "u4"},
        {"name": "Song E", "artists": ["Artist E"], "uri": "spotify:track:5", "spotify_url": "u5"},
    ]

    with patch("api.generate_playlist_suggestion", return_value=fake_sug):
        with patch("api.search_tracks_for_suggestions", return_value=fake_tracks):
            resp = client.post(
                "/generate-playlist",
                json={
                    "mood": "chill",
                    "genres": ["indie"],
                    "seed_artists": ["Artist A"],
                    "limit": 5,
                },
            )
            assert resp.status_code == 200
            data = resp.json()
            assert isinstance(data, dict)
            assert "uris" in data
            assert len(data["uris"]) == 5
            assert data["uris"][0] == "spotify:track:1"