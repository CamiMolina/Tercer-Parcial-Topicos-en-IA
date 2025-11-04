import os
from typing import List, Optional
from dotenv import load_dotenv
load_dotenv()

# Spotify
import spotipy
from spotipy.oauth2 import SpotifyOAuth
import time
from typing import Union

# LLM helper
from agent import llm_generate

# configure tokens
SPOTIPY_CLIENT_ID = os.getenv("SPOTIPY_CLIENT_ID")
SPOTIPY_CLIENT_SECRET = os.getenv("SPOTIPY_CLIENT_SECRET")
SPOTIPY_REDIRECT_URI = os.getenv("SPOTIPY_REDIRECT_URI", "http://localhost:8000/callback")


def configure_spotify_oauth():
    scope = "playlist-modify-public playlist-modify-private user-read-private"
    oauth = SpotifyOAuth(
        client_id=SPOTIPY_CLIENT_ID,
        client_secret=SPOTIPY_CLIENT_SECRET,
        redirect_uri=SPOTIPY_REDIRECT_URI,
        scope=scope,
    )
    return oauth



# --- Additional Spotify helpers ---

def get_audio_features(track_uris: List[str]) -> List[dict]:
    """Fetch audio features for a list of Spotify track URIs.

    Returns a list of audio feature dicts as returned by Spotify API.
    """
    sp = spotipy.Spotify(client_credentials_manager=spotipy.oauth2.SpotifyClientCredentials(
        client_id=SPOTIPY_CLIENT_ID, client_secret=SPOTIPY_CLIENT_SECRET
    ))
    # Spotify expects track IDs, not full URIs
    ids = [u.split(":")[-1] if ":" in u else u for u in track_uris]
    return sp.audio_features(ids)


def search_track_by_title_artist(title: str, artist: str) -> Optional[dict]:
    """Search for a single track by title and artist; return track dict or None."""
    sp = spotipy.Spotify(client_credentials_manager=spotipy.oauth2.SpotifyClientCredentials(
        client_id=SPOTIPY_CLIENT_ID, client_secret=SPOTIPY_CLIENT_SECRET
    ))
    q = f"track:{title} artist:{artist}"
    res = sp.search(q=q, type="track", limit=1)
    items = res.get("tracks", {}).get("items", [])
    return items[0] if items else None


def get_recommendations_by_tracks(seed_track_uris: List[str], limit: int = 10) -> List[dict]:
    sp = spotipy.Spotify(client_credentials_manager=spotipy.oauth2.SpotifyClientCredentials(
        client_id=SPOTIPY_CLIENT_ID, client_secret=SPOTIPY_CLIENT_SECRET
    ))
    seed_tracks = [u.split(":")[-1] if ":" in u else u for u in seed_track_uris][:5]
    recs = sp.recommendations(seed_tracks=seed_tracks, limit=limit)
    return recs.get("tracks", [])


def generate_playlist_suggestion(mood: Optional[str], genres: List[str], seed_artists: List[str], limit: int) -> str:
    """Builds a prompt and queries the configured LLM to get a textual playlist suggestion.

    Returns a plain text that lists tracks or suggestions the next step can map to Spotify tracks.
    """
    prompt_parts = [f"Generate a playlist of {limit} songs"]
    if mood:
        prompt_parts.append(f"Mood/vibe: {mood}")
    if genres:
        prompt_parts.append(f"Genres: {', '.join(genres)}")
    if seed_artists:
        prompt_parts.append(f"Seed artists: {', '.join(seed_artists)}")

    prompt_parts.append(
        "Respond with a numbered list where each line contains: Song Title - Primary Artist. Do not include Spotify URLs."
    )

    prompt = "\n".join(prompt_parts)
    # Use central agent llm wrapper
    resp = llm_generate(prompt, temperature=0.8, max_tokens=min(4000, 1500))

    # Defensive guard: if the LLM wrapper returns an error marker or empty output,
    # raise an exception so upstream handlers can return a clear 502 to the client.
    if not resp:
        raise RuntimeError("LLM returned empty response")
    if isinstance(resp, str) and (resp.startswith("[LLM_ERROR]") or resp.startswith("[ERROR]") or resp.startswith("[ERROR]")):
        # propagate the error details
        raise RuntimeError(f"LLM error: {resp}")

    return resp


# --- Spotify utilities ---

def search_tracks_for_suggestions(suggestion_text: str, limit: int = 10, seed_artists: Optional[List[str]] = None, genres: Optional[List[str]] = None) -> List[dict]:
    """Parse the suggestion text into lines and search Spotify for each track.

    Returns a list of track dicts: {name, artists, uri, spotify_url}
    """
    sp = spotipy.Spotify(client_credentials_manager=spotipy.oauth2.SpotifyClientCredentials(
        client_id=SPOTIPY_CLIENT_ID, client_secret=SPOTIPY_CLIENT_SECRET
    ))

    results = []
    # naive parsing: split lines, take first N entries
    lines = [l.strip() for l in suggestion_text.splitlines() if l.strip()]
    import re

    for line in lines:
        if len(results) >= limit:
            break
        # Remove common numbering prefixes like '1.' or '1)'
        line = re.sub(r'^\s*\d+\s*[\.|\)]\s*', '', line)
        # try to split by ' - ' or ' — ' or ' – '
        if " - " in line or " — " in line or " – " in line:
            sep = " - " if " - " in line else (" — " if " — " in line else " – ")
            title, artist = [p.strip() for p in line.split(sep, 1)]
            query = f"track:{title} artist:{artist}"
        else:
            # fallback: use the whole line as a free-form query
            query = line
        try:
            search = sp.search(q=query, type="track", limit=1)
            items = search.get("tracks", {}).get("items", [])
            if items:
                t = items[0]
                results.append({
                    "name": t["name"],
                    "artists": [a["name"] for a in t["artists"]],
                    "uri": t["uri"],
                    "spotify_url": t["external_urls"]["spotify"],
                })
        except Exception:
            continue

    # If we found fewer than requested, return what we have
    if len(results) >= limit:
        return results

    # Try to fill remaining slots using Spotify recommendations (seed artists or genres)
    missing = limit - len(results)
    try:
        seed_artist_ids: List[str] = []
        if seed_artists:
            # resolve artist names to artist IDs (take up to 5)
            for name in seed_artists:
                if len(seed_artist_ids) >= 5:
                    break
                try:
                    res = sp.search(q=f"artist:{name}", type="artist", limit=1)
                    items = res.get("artists", {}).get("items", [])
                    if items:
                        seed_artist_ids.append(items[0]["id"])
                except Exception:
                    continue

        seed_genres = genres or []

        # Spotify requires at least one seed (artist/genre/track). Provide whatever we have.
        recs = None
        if seed_artist_ids or seed_genres:
            recs = sp.recommendations(seed_artists=seed_artist_ids[:5], seed_genres=seed_genres[:5], limit=missing)
        else:
            # No explicit seeds found; try a generic recommendations call using a popular genre if available
            recs = sp.recommendations(seed_genres=["pop"], limit=missing)

        if recs:
            for t in recs.get("tracks", []):
                if len(results) >= limit:
                    break
                results.append({
                    "name": t["name"],
                    "artists": [a["name"] for a in t["artists"]],
                    "uri": t["uri"],
                    "spotify_url": t["external_urls"].get("spotify"),
                })
    except Exception:
        # silent fallback — return whatever we matched so far
        pass

    return results


def _ensure_user_access_token(token_or_info: Union[str, dict]) -> str:
    """Ensure we have a valid user access token.

    Accepts either a raw access token string or a token_info dict (as returned by SpotifyOAuth).
    If a token_info dict is provided and it appears expired, attempt to refresh it using
    the configured SpotifyOAuth instance. Returns a usable access token string.
    """
    # raw string: just return
    if isinstance(token_or_info, str):
        return token_or_info

    # token_info-like dict
    token_info = token_or_info or {}
    access_token = token_info.get("access_token")
    expires_at = token_info.get("expires_at")

    if expires_at:
        try:
            if time.time() >= float(expires_at):
                # expired -> need refresh
                refresh_token = token_info.get("refresh_token")
                if not refresh_token:
                    raise RuntimeError("No refresh_token available to refresh access token")
                oauth = configure_spotify_oauth()
                new = oauth.refresh_access_token(refresh_token)
                # spotify-oauth returns a dict with access_token and possibly new refresh_token
                access_token = new.get("access_token") or access_token
                # merge back fields (not persisted on server-side in this alpha)
                token_info.update(new)
        except Exception as e:
            # surface the failure to caller
            raise RuntimeError(f"Failed to refresh Spotify token: {e}")

    return access_token


def create_spotify_playlist_for_user(user_token: Union[str, dict], name: Optional[str], uris: List[str]) -> dict:
    """Creates a playlist on behalf of the user using their access token (short-lived)

    Accepts either a raw access token string or a token_info dict. If a token_info dict is
    provided and expired, this will attempt to refresh it using the configured SpotifyOAuth.

    Returns the playlist metadata from Spotify.
    """
    print("token:", user_token)
    access_token = _ensure_user_access_token(user_token)
    if not access_token:
        raise RuntimeError("No valid Spotify access token available")

    sp = spotipy.Spotify(auth=access_token)
    me = sp.current_user()
    user_id = me["id"]
    playlist_name = name or "Generated Playlist"
    playlist = sp.user_playlist_create(user_id, playlist_name, public=False)
    sp.playlist_add_items(playlist_id=playlist["id"], items=uris)
    return playlist
