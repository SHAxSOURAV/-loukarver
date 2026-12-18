# Relationship Wellness Platform (`Samesy`)

A full-stack couples & relationship wellness platform featuring check-ins, daily rituals, streaks, shared moods, watch parties, music, vibe checks, vibe cards, shared dates/milestones, maps, notifications, proposals, and real-time WebSocket communication.

---

## Repository Branches

| Branch | Component |
|---|---|
| `backend` | FastAPI + MongoDB (Motor) REST API & WebSockets *(default branch)* |
| `frontend` | Mobile / client application |
| `dashboard` | Admin dashboard |

---

## Backend Tech Stack (`backend` branch)

- **API Framework:** FastAPI + Uvicorn (async)
- **Database:** MongoDB (`motor`)
- **Auth:** JWT (`pyjwt`) with access/refresh tokens
- **Media & Storage:** AWS S3 (`boto3`), CloudFront, OpenCV, `imageio-ffmpeg`
- **Integrations:** YouTube, OneSignal push notifications, MapTiler, SMTP
- **Scheduling:** APScheduler

---

## Key Modules (`app/routers/`)

- **Core & Auth:** `auth`, `relationships`, `us`, `lifecycle`, `admin`, `legal`, `faq`, `reports`
- **Wellness & Engagement:** `checkin`, `rituals`, `streak`, `mood`, `energy`, `vibe_check`, `vibe_card`, `vibe_pulse`
- **Shared Experiences:** `dates`, `vibe_dates`, `milestone`, `thread`, `interactions`, `ideas`, `play`, `music`, `watch`, `secret`, `proposals`, `map`, `notification`, `upload`

---

## Quickstart (Backend)

```bash
git clone https://github.com/SHAxSOURAV/relationship-wellness-platform.git
cd relationship-wellness-platform

python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

cp .env.example .env
# Configure MongoDB, JWT secrets, SMTP, AWS S3, and optional integrations in .env

# Run with uv (recommended) or pip
uv sync
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Or with Docker Compose:

```bash
docker compose up --build
```

---

## Security Notes

- Wildcard `"*"` removed from CORS `allow_origins` when `allow_credentials=True` is enabled (set `FRONTEND_URL` in `.env` for production).
- Never commit `.env` or secret keys.
- `MONGO_DB_NAME` defaults to the existing database name (`loukarver`) to preserve backward compatibility with existing deployments.
