import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_files_exist():
    expected = [
        "api.py",
        "tools.py",
        "agent.py",
        "database.py",
        "README.md",
        ".env.example",
        "pyproject.toml",
    ]
    for fname in expected:
        p = ROOT / fname
        assert p.exists(), f"Missing {p}"


def test_api_contains_endpoints():
    p = ROOT / "api.py"
    text = p.read_text(encoding="utf-8")
    assert "@app.post(\"/recommend\")" in text or "@app.get(\"/recommend\")" in text, "api.py missing /recommend endpoint"
    assert "/spotify/login" in text, "api.py missing /spotify/login"
    assert "/create-playlist" in text, "api.py missing /create-playlist"
    assert "/generate-playlist" in text, "api.py missing /generate-playlist"
