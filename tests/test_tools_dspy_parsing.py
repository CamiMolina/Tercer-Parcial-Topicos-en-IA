from unittest.mock import patch
import tools
import agent


def test_generate_playlist_suggestion_uses_dspy_text():
    class FakeResp:
        def __init__(self, text):
            self.text = text

    class FakeLM:
        def __call__(self, prompt, **kwargs):
            return FakeResp("1. Fake Song - Fake Artist\n2. Another - Artist")

    # tools imported llm_generate at module import time from agent, so patch tools.llm_generate directly
    with patch("tools.llm_generate", return_value=FakeResp("1. Fake Song - Fake Artist\n2. Another - Artist").text):
        # generate should return the LM's text unchanged
        txt = tools.generate_playlist_suggestion(mood="happy", genres=["pop"], seed_artists=["Artist X"], limit=2)
        assert "Fake Song" in txt
        assert "Another - Artist" in txt


def test_search_tracks_parsing_and_recommendation_fill():
    # Suggestion text with varied separators and numbering
    suggestion_text = (
        "1) Song A - Artist A\n"
        "2. Song B — Artist B\n"
        "3 Song C – Artist C\n"
        "4) Unknown Song\n"
        "5) Another Unknown"
    )

    # Fake Spotify client
    class FakeSpotify:
        def __init__(self, *args, **kwargs):
            pass

        def search(self, q, type, limit):
            # return a match only for Song A and Song B
            if "Song A" in q:
                return {"tracks": {"items": [{"name": "Song A", "artists": [{"name": "Artist A"}], "uri": "spotify:track:A", "external_urls": {"spotify": "uA"}}]}}
            if "Song B" in q or "Artist B" in q:
                return {"tracks": {"items": [{"name": "Song B", "artists": [{"name": "Artist B"}], "uri": "spotify:track:B", "external_urls": {"spotify": "uB"}}]}}
            # otherwise no results
            return {"tracks": {"items": []}}

        def recommendations(self, seed_artists=None, seed_genres=None, limit=10):
            # Return fake recommendation tracks to fill the missing slots
            return {
                "tracks": [
                    {"name": "Rec 1", "artists": [{"name": "Rec Artist 1"}], "uri": "spotify:track:REC1", "external_urls": {"spotify": "uREC1"}},
                    {"name": "Rec 2", "artists": [{"name": "Rec Artist 2"}], "uri": "spotify:track:REC2", "external_urls": {"spotify": "uREC2"}},
                    {"name": "Rec 3", "artists": [{"name": "Rec Artist 3"}], "uri": "spotify:track:REC3", "external_urls": {"spotify": "uREC3"}},
                ]
            }

    # Patch both Spotify and the credentials helper to avoid environment checks
    class DummyCreds:
        def __init__(self, *a, **k):
            pass

    with patch("spotipy.Spotify", FakeSpotify):
        with patch("spotipy.oauth2.SpotifyClientCredentials", DummyCreds):
            results = tools.search_tracks_for_suggestions(suggestion_text, limit=5, seed_artists=["Artist A"], genres=["indie"])
        # Should return exactly 5 results (2 found + 3 filled by recommendations)
        assert len(results) == 5
        uris = [r["uri"] for r in results]
        assert "spotify:track:A" in uris
        assert "spotify:track:B" in uris
        # recommendations provided REC1/REC2 should appear
        assert "spotify:track:REC1" in uris or "spotify:track:REC2" in uris
