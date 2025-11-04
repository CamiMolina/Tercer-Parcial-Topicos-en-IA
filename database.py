import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "playlists.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS playlists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            spotify_playlist_id TEXT NOT NULL,
            name TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    conn.close()


from typing import Optional


def save_playlist(spotify_playlist_id: str, name: Optional[str] = None) -> int:
    """Save a created playlist reference into the local sqlite DB.

    Returns the inserted row id.
    """
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO playlists (spotify_playlist_id, name) VALUES (?, ?)",
        (spotify_playlist_id, name),
    )
    conn.commit()
    rowid = cur.lastrowid
    conn.close()
    return rowid


if __name__ == "__main__":
    init_db()
