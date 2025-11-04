import os
import threading
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import requests
from dotenv import load_dotenv
import spotipy
from spotipy.oauth2 import SpotifyOAuth
import json
from pathlib import Path
from typing import Optional

load_dotenv()

API_BASE = os.getenv("API_BASE", "http://127.0.0.1:8000")
SPOTIPY_CLIENT_ID = os.getenv("SPOTIPY_CLIENT_ID")
SPOTIPY_CLIENT_SECRET = os.getenv("SPOTIPY_CLIENT_SECRET")
SPOTIPY_REDIRECT_URI = os.getenv("SPOTIPY_REDIRECT_URI", "http://127.0.0.1:8080/callback")
SCOPE = "playlist-modify-public playlist-modify-private user-read-private"


class OAuthCallbackHandler(BaseHTTPRequestHandler):
    server_version = "SimpleOAuth/0.1"

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        code = qs.get("code", [None])[0]
        state = qs.get("state", [None])[0]
        # store on the server object for the main thread
        self.server.auth_code = code
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<html><body><h2>Authorization received. You may close this window.</h2></body></html>")


def start_local_server(listen_host: str, listen_port: int) -> HTTPServer:
    server = HTTPServer((listen_host, listen_port), OAuthCallbackHandler)
    server.auth_code = None
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def save_token_info(token_info: dict, path: Path) -> None:
    """Save token info as JSON to the given path."""
    path = Path(path)
    with path.open("w", encoding="utf-8") as f:
        json.dump(token_info, f, indent=2)


def load_token_info(path: Path) -> Optional[dict]:
    path = Path(path)
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def token_is_expired(token_info: dict) -> bool:
    """Simple expiry check. Expects 'expires_at' (unix timestamp) or 'expires_in'."""
    if not token_info:
        return True
    expires_at = token_info.get("expires_at")
    if expires_at:
        import time
        return time.time() >= float(expires_at)
    # fallback: if expires_in provided, assume it's fresh (no persisted expiry), so not expired
    return False


def refresh_token_if_needed(token_path: Path, oauth: SpotifyOAuth) -> dict:
    """Load token info from path, refresh if expired, save and return latest token_info."""
    token_info = load_token_info(token_path)
    if not token_info:
        raise RuntimeError("No token info available to refresh")
    if not token_is_expired(token_info):
        return token_info

    refresh_token = token_info.get("refresh_token")
    if not refresh_token:
        raise RuntimeError("No refresh_token available to refresh access token")

    new = oauth.refresh_access_token(refresh_token)
    # Merge fields
    token_info.update(new)
    save_token_info(token_info, token_path)
    return token_info


def obtain_user_token(headless: bool = False, auth_code: Optional[str] = None):
    """Obtain a Spotify user token.

    If headless is False (default), open a local HTTP server and a browser
    to capture the OAuth callback. If headless is True, print the auth URL
    and prompt the user to paste the redirect URL (or the `code` value).
    """
    # Parse redirect URI host/port
    parsed = urlparse(SPOTIPY_REDIRECT_URI)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8080

    oauth = SpotifyOAuth(
        client_id=SPOTIPY_CLIENT_ID,
        client_secret=SPOTIPY_CLIENT_SECRET,
        redirect_uri=SPOTIPY_REDIRECT_URI,
        scope=SCOPE,
    )

    auth_url = oauth.get_authorize_url()

    # If an explicit auth code is provided via parameter or env, use it (CI-friendly)
    if auth_code:
        code = auth_code
        token_info = oauth.get_access_token(code)
        return token_info if isinstance(token_info, dict) else {"access_token": token_info}

    env_code = os.getenv("SPOTIPY_AUTH_CODE")
    if env_code:
        code = env_code
        token_info = oauth.get_access_token(code)
        return token_info if isinstance(token_info, dict) else {"access_token": token_info}

    if headless or os.getenv("HEADLESS", "false").lower() in ("1", "true", "yes"):
        # Headless: print URL and ask user to paste the redirect URL or code
        print("Headless mode: open the following URL in a browser on any machine with access:")
        print(auth_url)
        print("")
        redirected = input("After authorizing, paste the full redirected URL here (or just the 'code' value):\n")
        # Try to extract code from the pasted value
        try:
            maybe_parsed = urlparse(redirected.strip())
            qs = parse_qs(maybe_parsed.query)
            code = qs.get("code", [redirected.strip()])[0]
        except Exception:
            code = redirected.strip()

        if not code:
            raise RuntimeError("No authorization code provided")

        token_info = oauth.get_access_token(code)
        return token_info if isinstance(token_info, dict) else {"access_token": token_info}

    # Interactive GUI flow: open browser and start local server to capture callback
    print("Opening browser for Spotify authorization...")
    webbrowser.open(auth_url)

    server = start_local_server(host, port)
    print(f"Waiting for callback on {host}:{port} ...")

    # Wait until auth_code is set (with a timeout)
    import time
    timeout = 120
    poll = 0
    while server.auth_code is None and poll < timeout:
        time.sleep(1)
        poll += 1

    code = server.auth_code
    server.shutdown()

    if not code:
        raise RuntimeError("Did not receive authorization code within timeout")

    token_info = oauth.get_access_token(code)
    return token_info if isinstance(token_info, dict) else {"access_token": token_info}


def run_flow(headless: bool = False, auth_code: Optional[str] = None):
    # Prepare token storage and SpotifyOAuth helper
    token_path = Path(__file__).parent / "spotify_token.json"
    oauth = SpotifyOAuth(
        client_id=SPOTIPY_CLIENT_ID,
        client_secret=SPOTIPY_CLIENT_SECRET,
        redirect_uri=SPOTIPY_REDIRECT_URI,
        scope=SCOPE,
    )

    # 1) Try to load existing token and refresh if needed, otherwise run full auth flow
    token_info = load_token_info(token_path)
    if token_info:
        try:
            token_info = refresh_token_if_needed(token_path, oauth)
            print("Loaded and refreshed token info from disk.")
        except Exception as e:
            print(f"Token refresh failed or not possible: {e}. Falling back to interactive auth.")
            token_info = obtain_user_token(headless=headless, auth_code=auth_code)
            try:
                save_token_info(token_info, token_path)
            except Exception as e2:
                print(f"Warning: failed to save token info: {e2}")
    else:
        token_info = obtain_user_token(headless=headless, auth_code=auth_code)
        try:
            save_token_info(token_info, token_path)
            print(f"Saved token info to {token_path}")
        except Exception as e:
            print(f"Warning: failed to save token info: {e}")

    access_token = token_info.get("access_token")
    print("Got access token.")

    # 2) call /generate-playlist on the API to get URIs
    payload = {
        "mood": "chill",
        "genres": ["indie"],
        "seed_artists": ["Tame Impala"],
        "limit": 5,
    }

    print("Requesting playlist suggestion from API...")
    gen_resp = requests.post(f"{API_BASE}/generate-playlist", json=payload)
    gen_resp.raise_for_status()
    data = gen_resp.json()
    uris = data.get("uris", [])
    tracks = data.get("tracks", [])
    print(f"Received {len(uris)} URIs from API")

    if not uris:
        print("No URIs returned by server; aborting.")
        return

    # 3) call /create-playlist with the user token and uris
    create_payload = {
        "spotify_user_token": access_token,
        "name": "API Generated Playlist",
        "uris": uris,
    }

    print("Creating playlist on Spotify via API...")
    create_resp = requests.post(f"{API_BASE}/create-playlist", json=create_payload)
    create_resp.raise_for_status()
    playlist = create_resp.json()
    print("Playlist created:")
    print(playlist.get("external_urls", {}))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Example client: login -> generate playlist -> create playlist")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode (print URL and paste redirect)")
    parser.add_argument("--auth-code", type=str, help="Provide an auth code directly (non-interactive)")
    parser.add_argument("--api-base", type=str, help="API base URL (overrides API_BASE env)")
    args = parser.parse_args()
    if args.api_base:
        API_BASE = args.api_base
    run_flow(headless=args.headless, auth_code=args.auth_code)
