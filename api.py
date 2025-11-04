from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional
import os
from dotenv import load_dotenv

from tools import (
    configure_spotify_oauth,
    generate_playlist_suggestion,
    search_tracks_for_suggestions,
    create_spotify_playlist_for_user,
)
import database

load_dotenv()

app = FastAPI(title="Music Recommender & Playlist Generator (alpha)")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MIN_SONGS = int(os.getenv("MIN_PLAYLIST_SONGS", "5"))


class RecommendRequest(BaseModel):
    mood: Optional[str] = Field(None, description="Free-text mood or vibe, e.g. 'chill', 'workout'")
    genres: Optional[List[str]] = Field(default_factory=list)
    seed_artists: Optional[List[str]] = Field(default_factory=list)
    limit: int = Field(10, description="Number of tracks to return (minimum 5)")


class CreatePlaylistRequest(BaseModel):
    spotify_user_token: str = Field(..., description="A user access token obtained from Spotify OAuth (short-lived)")
    name: Optional[str] = Field(None, description="Name for the new Spotify playlist")
    uris: List[str] = Field(..., description="List of Spotify track URIs to add to the playlist")


@app.post("/recommend")
async def recommend(payload: RecommendRequest):
    # enforce minimum
    if payload.limit < MIN_SONGS:
        raise HTTPException(status_code=400, detail=f"limit must be >= {MIN_SONGS}")

    # produce a textual suggestion (list of tracks/seed ideas) via LLM
    prompt_text = generate_playlist_suggestion(
        mood=payload.mood,
        genres=payload.genres,
        seed_artists=payload.seed_artists,
        limit=payload.limit,
    )

    # Try to map the LLM suggestion to actual Spotify tracks
    tracks = search_tracks_for_suggestions(
        prompt_text,
        limit=payload.limit,
        seed_artists=payload.seed_artists,
        genres=payload.genres,
    )

    return JSONResponse({"suggestion_text": prompt_text, "tracks": tracks})


@app.get("/spotify/login")
def spotify_login():
    oauth = configure_spotify_oauth()
    auth_url = oauth.get_authorize_url()
    return RedirectResponse(auth_url)


@app.get("/spotify/callback")
def spotify_callback(request: Request):
    # Spotify will redirect with ?code=...&state=...
    params = dict(request.query_params)
    code = params.get("code")
    if not code:
        raise HTTPException(status_code=400, detail="Missing code in callback")

    oauth = configure_spotify_oauth()
    token_info = oauth.get_access_token(code)

    # Return token info to client (alpha). In production, store tokens server-side and issue own auth.
    return JSONResponse(token_info)


@app.post("/create-playlist")
async def create_playlist(payload: CreatePlaylistRequest):
    if len(payload.uris) < MIN_SONGS:
        raise HTTPException(status_code=400, detail=f"playlist must have at least {MIN_SONGS} songs")

    try:
        playlist = create_spotify_playlist_for_user(payload.spotify_user_token, payload.name, payload.uris)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    # persist playlist reference locally
    try:
        database.init_db()
        database.save_playlist(playlist.get("id"), playlist.get("name"))
    except Exception:
        # non-fatal: if saving fails we still return the playlist
        pass

    return JSONResponse(playlist)


@app.post("/generate-playlist")
async def generate_playlist(payload: RecommendRequest):
    """Generate a playlist (Spotify URIs only) based on the provided request.

    This is similar to `/recommend` but returns only the URIs and basic metadata.
    """
    if payload.limit < MIN_SONGS:
        raise HTTPException(status_code=400, detail=f"limit must be >= {MIN_SONGS}")

    prompt_text = generate_playlist_suggestion(
        mood=payload.mood,
        genres=payload.genres,
        seed_artists=payload.seed_artists,
        limit=payload.limit,
    )

    tracks = search_tracks_for_suggestions(
        prompt_text,
        limit=payload.limit,
        seed_artists=payload.seed_artists,
        genres=payload.genres,
    )

    uris = [t.get("uri") for t in tracks]
    return JSONResponse({"uris": uris, "tracks": tracks, "suggestion_text": prompt_text})


@app.get("/health")
def health():
    return {"status": "ok"}
