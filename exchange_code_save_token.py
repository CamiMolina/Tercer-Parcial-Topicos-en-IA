#!/usr/bin/env python3
"""Exchange a Spotify authorization code for token_info and save to spotify_token.json

Usage:
  python exchange_code_save_token.py --code <AUTH_CODE>
  python exchange_code_save_token.py
The script will prompt for the code if not provided.
"""
import os
import json
import argparse
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

try:
    from spotipy.oauth2 import SpotifyOAuth
except Exception:
    print("spotipy not installed. Install with: pip install spotipy")
    raise

SPOTIPY_CLIENT_ID = os.getenv("SPOTIPY_CLIENT_ID")
SPOTIPY_CLIENT_SECRET = os.getenv("SPOTIPY_CLIENT_SECRET")
SPOTIPY_REDIRECT_URI = os.getenv("SPOTIPY_REDIRECT_URI", "http://127.0.0.1:8080/callback")

TOKEN_PATH = Path(__file__).parent / "spotify_token.json"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", type=str, help="Authorization code from the callback URL")
    args = parser.parse_args()

    if not SPOTIPY_CLIENT_ID or not SPOTIPY_CLIENT_SECRET:
        print("SPOTIPY_CLIENT_ID and SPOTIPY_CLIENT_SECRET must be set in the environment or .env file.")
        return

    code = args.code
    if not code:
        code = input("Paste the 'code' value from the Spotify redirect URL (?code=...):\n").strip()

    if not code:
        print("No code provided; aborting.")
        return

    oauth = SpotifyOAuth(client_id=SPOTIPY_CLIENT_ID, client_secret=SPOTIPY_CLIENT_SECRET, redirect_uri=SPOTIPY_REDIRECT_URI)
    try:
        token_info = oauth.get_access_token(code)
    except Exception as e:
        print("Failed to exchange code:", e)
        return

    # Ensure dict form
    if not isinstance(token_info, dict):
        token_info = {"access_token": token_info}

    # calculate expires_at if not present
    import time
    if "expires_at" not in token_info and "expires_in" in token_info:
        token_info["expires_at"] = int(time.time()) + int(token_info.get("expires_in", 0))

    with TOKEN_PATH.open("w", encoding="utf-8") as f:
        json.dump(token_info, f, indent=2)

    print(f"Saved token_info to {TOKEN_PATH}")


if __name__ == "__main__":
    main()
