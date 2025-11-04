# Generador de playlists con FastAPI y LLM (alpha)

Este repositorio es un prototipo (alpha) que demuestra cómo combinar un modelo de lenguaje (LLM) con la API de Spotify para generar recomendaciones musicales y crear playlists en la cuenta de un usuario.

## Principales componentes

- api.py — API REST con endpoints para generar recomendaciones y crear playlists.
- tools.py — utilidades para Spotify (búsqueda, recomendaciones, creación de playlists) y orquestación con el LLM.
- agent.py — envoltorio para el LLM (dspy con fallback a OpenAI).
- client_example.py — cliente de ejemplo que realiza el flujo completo (OAuth → generar → crear).
- `database.py` — helper SQLite para persistencia mínima (opcional).
- `tests/` — pruebas unitarias que mockean LLM y Spotipy para ejecutar una demo reproducible.

## Tecnologías

- Python 3.9+
- FastAPI + Uvicorn
- dspy (LLM, opcional) y OpenAI (fallback)
- Spotipy (cliente para la Web API de Spotify)
- SQLite (persistencia simple)

---

## Resumen del flujo

1. El cliente obtiene autorización del usuario con OAuth (scopes: `playlist-modify-public`, `playlist-modify-private`, `user-read-private`).
2. El cliente llama `POST /generate-playlist` para obtener URIs de Spotify (el servidor usa LLM → mapea a pistas → rellena con recomendaciones si hace falta).
3. El cliente llama `POST /create-playlist` con el token de usuario y las URIs. El servidor crea la playlist en la cuenta del usuario.

---

## Endpoints principales

- POST `/recommend`  
  Body JSON:

  ```json
  {
    "mood": "chill",
    "genres": ["indie"],
    "seed_artists": ["Tame Impala"],
    "limit": 10
  }
  ```

  Respuesta:

  ```json
  { "suggestion_text": "...", "tracks": [...] }
  ```

- POST `/generate-playlist`  
  Body JSON igual que `/recommend`. Respuesta:

  ```json
  { "uris": [...], "tracks": [...], "suggestion_text": "..." }
  ```

- POST `/create-playlist`  
  Body JSON:

  ```json
  {
    "spotify_user_token": "<access_token_or_token_info>",
    "name": "Mi Playlist",
    "uris": ["spotify:track:..."]
  }
  ```

  Crea la playlist en la cuenta del usuario y devuelve los metadatos de la playlist.

- GET `/spotify/login`  
  Redirige al usuario a la pantalla de consentimiento de Spotify (útil para demos rápidas).

- GET `/spotify/callback`  
  Endpoint de callback que intercambia `code` por `token_info` (comportamiento alpha: devuelve token_info en la respuesta). En producción deberías persistirlo en el servidor.

---

## Variables de entorno (ver `.env.example`)

- `SPOTIPY_CLIENT_ID`
- `SPOTIPY_CLIENT_SECRET`
- `SPOTIPY_REDIRECT_URI` (ej.: `http://127.0.0.1:8080/callback` o `http://127.0.0.1:8000/spotify/callback`)
- `OPENAI_API_KEY` (opcional: usado como fallback si dspy no está disponible)
- `DSPY_MODEL` (por defecto `openai/gpt-4o-mini`)
- `DSPY_MAX_TOKENS` (por defecto `4000`)
- `MIN_PLAYLIST_SONGS` (por defecto `5`)

Dónde obtener `SPOTIPY_CLIENT_ID` y `SPOTIPY_CLIENT_SECRET`:

1. Ir a https://developer.spotify.com/dashboard/applications
2. Crear una app y copiar Client ID y Client Secret.
3. En “Edit Settings” añadir la/s Redirect URI que usarás (por ejemplo `http://127.0.0.1:8080/callback` para el cliente local o `http://127.0.0.1:8000/spotify/callback` para la callback del servidor). Guardar.

---

## Token persistence

El client_example.py guarda el `token_info` en `<project-root>/spotify_token.json` tras autorizar al usuario. Ese JSON contiene `access_token`, `refresh_token` y metadatos de expiración. Trátalo como sensible y no lo publiques.

---

## Demo rápido (PowerShell)

1. Desde PowerShell, posicionarte en el proyecto y establecer variables (ajusta valores):

```powershell
Set-Location -Path "C:\Users\Giga Servy\Desktop\cami\Final Cami Topicos IA\Segundo-Parcial-Topicos-en-IA"
$env:SPOTIPY_CLIENT_ID = "your_client_id"
$env:SPOTIPY_CLIENT_SECRET = "your_client_secret"
$env:SPOTIPY_REDIRECT_URI = "http://127.0.0.1:8080/callback"
$env:OPENAI_API_KEY = "sk-..."   # opcional
```

2. Inicia la API:

```powershell
python -m uvicorn api:app --host 127.0.0.1 --port 8000 --reload
```

3. Ejecuta el cliente de ejemplo (interactivo, abrirá el navegador y capturará el callback):

```powershell
python client_example.py
```

- Para modo headless:

```powershell
python client_example.py --headless
```

(En headless imprimirá la URL de autorización para que la pegues en un navegador y, tras autorizar, pegues la URL de redirección o el `code` en la consola.)

---

## Comprobaciones y errores comunes

- `SpotifyOauthError: No client_id` — verifica que `SPOTIPY_CLIENT_ID` y `SPOTIPY_CLIENT_SECRET` estén definidos.
- 401/403 al crear playlist — el token de usuario no tiene los scopes necesarios (reautoriza y acepta los scopes).
- `[LLM_ERROR]` en logs — comprueba `OPENAI_API_KEY` o la configuración de `dspy`.
- Token expirado — la función `_ensure_user_access_token` intentará refrescarlo si pasas la estructura `token_info` y el servidor tiene credenciales de cliente.

---

## Notas para presentación de clase

- El prototipo demuestra integración entre LLM y un servicio real (Spotify).
- Puntos fuertes: flujo completo (OAuth, generación, creación), pruebas unitarias que mockean dependencias, manejo de refresh de tokens y fallback LLM.
- Limitaciones: actualmente el flujo es alpha — los tokens se devuelven/aceptan en endpoints (no seguro para producción), no hay UI, y las salidas del LLM pueden requerir limpieza adicional.

---

## Mejoras rápidas recomendadas antes de una demo

1. Preparar un script `demo_run.ps1` que arranque servidor y cliente en modo headless (opcional).
2. Grabar un pequeño vídeo de respaldo por si fallan servicios externos durante la demo.
3. Añadir una nota en el README explicando cómo persistir tokens en DB (si se quiere demo persistente y más segura).

---

## Autor

Camila Molina — Tópicos IA II (2025)
