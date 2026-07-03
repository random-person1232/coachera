"""Coachera API server.

Run from the backend/ directory:
    .venv\\Scripts\\uvicorn app.main:app --port 8000 --reload
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .database import UPLOAD_DIR, init_db
from .routers import auth, chat, editing, export, plans, quiz


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Coachera API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    # With the Next.js proxy (frontend/next.config.ts) the browser is always
    # same-origin, so CORS is effectively unused. These localhost entries stay
    # only as a fallback for hitting the API directly during local dev.
    allow_origins=[
        "http://localhost:5001",
        "http://127.0.0.1:5001",
        "http://100.100.84.106:5001",
        "http://192.168.0.217:5001"
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(plans.router)
app.include_router(editing.router)
app.include_router(chat.router)
app.include_router(export.router)
app.include_router(quiz.router)

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.get("/api/health")
def health():
    return {"ok": True, "service": "coachera"}
