import json
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
from pathlib import Path

import api


client = TestClient(api.app)


def make_fake_tracks(n=3):
    return [
        {"name": f"Song {i}", "artists": [f"Artist {i}"], "uri": f"spotify:track:{i}", "spotify_url": f"https://open.spotify.com/track/{i}"}
        for i in range(1, n + 1)
    ]


def test_recommend_endpoint_mocks_dspy_and_spotipy():
    # Mock the LLM suggestion and the spotify search mapping
    fake_suggestion = "1. Song 1 - Artist 1\n2. Song 2 - Artist 2\n3. Song 3 - Artist 3"
    fake_tracks = make_fake_tracks(3)

    # Patch the names as imported into the `api` module
    with patch("api.generate_playlist_suggestion", return_value=fake_suggestion) as gen_mock:
        with patch("api.search_tracks_for_suggestions", return_value=fake_tracks) as search_mock:
            resp = client.post("/recommend", json={"mood": "chill", "genres": ["indie"], "seed_artists": ["Artist 1"], "limit": 5})
            assert resp.status_code == 200
            data = resp.json()
            assert "suggestion_text" in data
            assert data["tracks"] == fake_tracks
            gen_mock.assert_called_once()
            search_mock.assert_called_once()


def test_create_playlist_endpoint_mocks_spotipy_and_db(tmp_path, monkeypatch):
    # Mock create_spotify_playlist_for_user to return a fake playlist
    fake_playlist = {"id": "pl_123", "name": "Test Playlist", "external_urls": {"spotify": "https://open.spotify.com/playlist/pl_123"}}

    def fake_create(user_token, name, uris):
        return fake_playlist

    # Monkeypatch database save to avoid touching real DB
    saved = {}

    def fake_save(spotify_playlist_id, name=None):
        saved["id"] = spotify_playlist_id
        saved["name"] = name
        return 1

    with patch("api.create_spotify_playlist_for_user", side_effect=fake_create) as create_mock:
        monkeypatch.setattr(api.database, "save_playlist", fake_save)
        payload = {"spotify_user_token": "fake_token", "name": "Test Playlist", "uris": ["spotify:track:1", "spotify:track:2", "spotify:track:3", "spotify:track:4", "spotify:track:5"]}
        resp = client.post("/create-playlist", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == fake_playlist["id"]
        assert saved.get("id") == fake_playlist["id"]
        create_mock.assert_called_once()
