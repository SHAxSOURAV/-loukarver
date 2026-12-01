from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, Query, status
from app.services.auth import decode_token
from bson import ObjectId
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.encoders import jsonable_encoder
import os
from app.routers import (
    relationships, auth, checkin, rituals, streak, us, 
    music, mood, lifecycle, energy, ideas, interactions, watch, secret, dates, thread, milestone, map, notification, vibe_check, vibe_card, play, vibe_dates, vibe_pulse, proposals, legal, upload, faq, admin, reports
)
from app.services.streak import streak_system
from app.services.mood import mood_service
from app.services.ideas import idea_service
from app.services.interactions import interaction_service
from app.services.secret import secret_service
from app.services.dates import date_service
from app.services.thread import thread_service
from app.services.milestone import milestone_service
from app.services.map import map_service
from app.services.notification import notification_service
from app.services.vibe_check import vibe_check_service
from app.services.vibe_card import vibe_card_service
from app.services.play import play_service
from app.services.vibe_dates import vibe_date_service
from app.services.vibe_pulse import vibe_pulse_service
from app.services.us import us_service
from app.services.lifecycle import lifecycle_service
from app.services.reports import report_service
from app.services.proposals import proposal_service
from app.services.energy import energy_service
from app.services.watch import watch_service
from app.services.youtube import youtube_service
from app.services.relationships import relationship_service
from app.core.config import settings
from app.core.websocket import ws_manager

import helpers.date_helper
import helpers.file_helper
import helpers.string_helper
import helpers.validation_helper

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    print(f"VALIDATION ERROR on {request.method} {request.url}")
    print(f"  Details: {exc.errors()}")
    return JSONResponse(
        status_code=422,
        content={"detail": jsonable_encoder(exc.errors())},
    )

# CORS configuration
origins = [
    "http://localhost:8081",
    "http://localhost:4002",
    "http://localhost:4003",
    "http://127.0.0.1:4002",
    "http://127.0.0.1:4003",
    "http://localhost:8082",
    "*",
]

if settings.FRONTEND_URL:
    origins.append(settings.FRONTEND_URL)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.tasks.date_watcher import start_date_watcher

@app.on_event("startup")
async def startup_event():
    import asyncio
    start_date_watcher()
    await asyncio.gather(
        relationship_service.init_indexes(),
        streak_system.init_indexes(),
        mood_service.seed_defaults(),
        idea_service.init_indexes(),
        idea_service.seed_defaults(),
        interaction_service.init_indexes(),
        secret_service.init_indexes(),
        date_service.init_indexes(),
        thread_service.init_indexes(),
        milestone_service.init_indexes(),
        map_service.init_indexes(),
        notification_service.init_indexes(),
        vibe_check_service.init_indexes(),
        vibe_card_service.init_indexes(),
        vibe_date_service.init_indexes(),
        vibe_pulse_service.init_indexes(),
        mood_service.init_indexes(),
        play_service.init_indexes(),
        us_service.init_indexes(),
        lifecycle_service.init_indexes(),
        report_service.init_indexes(),
        proposal_service.init_indexes(),
        youtube_service.init_indexes(),
        energy_service.init_indexes(),
        watch_service.init_indexes(),
        return_exceptions=True
    )
    
    # Start background scheduler
    from app.scheduler import start_scheduler
import utils.transport
import utils.session
    start_scheduler()

# Include Routers
app.include_router(relationships.router)
app.include_router(auth.router)
app.include_router(checkin.router)
app.include_router(rituals.router)
app.include_router(streak.router)
app.include_router(us.router)
app.include_router(music.router)
app.include_router(mood.router)
app.include_router(lifecycle.router)
app.include_router(energy.router)
app.include_router(ideas.router)
app.include_router(interactions.router)
app.include_router(watch.router)
app.include_router(secret.router)
app.include_router(dates.router)
app.include_router(thread.router)
app.include_router(milestone.router)
app.include_router(map.router)
app.include_router(notification.router)
app.include_router(vibe_check.router)
app.include_router(vibe_card.router)
app.include_router(play.router)
app.include_router(vibe_dates.router)
app.include_router(vibe_pulse.router)
app.include_router(proposals.router)
app.include_router(legal.router)
app.include_router(upload.router)
app.include_router(faq.router)
app.include_router(admin.router)
app.include_router(reports.router)

# Mount StaticFiles for uploaded files
os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")


@app.get("/invite/{invite_code}", response_class=HTMLResponse)
async def invite_landing(invite_code: str):
    clean_code = invite_code.strip().upper()
    inviter_name = "Your friend"
    try:
        val = await vibe_check_service.validate_invite(clean_code)
        if val and val.inviter_name:
            inviter_name = val.inviter_name
    except Exception:
        pass
    
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Join {inviter_name} on Samesy</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background-color: #F4EEE4;
      color: #1A1614;
      display: flex;
      justify-content: center;
      align-items: center;
      min-height: 100vh;
      margin: 0;
      padding: 20px;
      box-sizing: border-box;
    }}
    .card {{
      background: #FFFFFF;
      max-width: 440px;
      width: 100%;
      border-radius: 20px;
      padding: 36px 28px;
      box-shadow: 0 10px 30px rgba(0,0,0,0.06);
      text-align: center;
      border: 1px solid #E5DEC9;
    }}
    .logo {{
      font-size: 28px;
      font-weight: 700;
      color: #B8553E;
      margin-bottom: 8px;
      letter-spacing: -0.5px;
    }}
    .subtitle {{
      font-size: 15px;
      color: #8C7F75;
      margin-bottom: 24px;
      font-style: italic;
    }}
    .code-box {{
      background: #F4EEE4;
      border: 2px dashed #B8553E;
      border-radius: 12px;
      padding: 16px;
      font-size: 26px;
      font-family: monospace;
      font-weight: 700;
      letter-spacing: 4px;
      color: #1A1614;
      margin-bottom: 24px;
      word-break: break-all;
    }}
    .btn {{
      display: block;
      width: 100%;
      padding: 16px;
      background: #1C1C1E;
      color: #FFFFFF;
      text-decoration: none;
      font-weight: 600;
      font-size: 16px;
      border-radius: 12px;
      box-sizing: border-box;
      margin-bottom: 12px;
      transition: background 0.2s;
      border: none;
      cursor: pointer;
    }}
    .btn:hover {{
      background: #333336;
    }}
    .btn-secondary {{
      background: transparent;
      color: #B8553E;
      border: 1px solid #B8553E;
    }}
    .footer-note {{
      font-size: 13px;
      color: #8C7F75;
      margin-top: 20px;
      line-height: 1.5;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="logo">Samesy.</div>
    <div class="subtitle">{inviter_name} invited you to a Vibe Check!</div>
    <div class="code-box" id="invite-code">{clean_code}</div>
    <a href="samesy://invite/{clean_code}" class="btn">Open in Samesy App</a>
    <button onclick="copyCode()" id="copy-btn" class="btn btn-secondary">Copy Invite Code</button>
    <div class="footer-note">
      If the app doesn't open automatically, launch <strong>Samesy</strong> and paste this invite code during setup.
    </div>
  </div>
  <script>
    try {{
      window.location.href = "samesy://invite/{clean_code}";
    }} catch (e) {{}}
    function copyCode() {{
      const code = "{clean_code}";
      navigator.clipboard.writeText(code).then(() => {{
        const btn = document.getElementById('copy-btn');
        btn.innerText = "Copied to Clipboard!";
        btn.style.background = "#E5DEC9";
        setTimeout(() => {{
          btn.innerText = "Copy Invite Code";
          btn.style.background = "transparent";
        }}, 2500);
      }}).catch(() => {{
        alert("Invite code: " + code);
      }});
    }}
  </script>
</body>
</html>"""
    return HTMLResponse(content=html)

@app.get("/")
async def root():
    return {"message": "Aligned Backend is Running.."}

@app.websocket("/ws/notifications/{user_id}")
async def websocket_notifications(
    websocket: WebSocket,
    user_id: str,
    token: str = Query(None)
):
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    payload = decode_token(token, secret=settings.SECRET_KEY)
    if not payload or payload.get("type") != "access" or payload.get("user_id") != user_id:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        user = await relationship_service.collection.find_one({"_id": ObjectId(user_id)})
        if not user or user.get("is_blocked") or user.get("is_deleted"):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await ws_manager.connect(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except Exception:
        ws_manager.disconnect(user_id, websocket)
