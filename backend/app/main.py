"""StockSaathi FastAPI application entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db.database import init_db
from app.routers import extras, inventory_actions, plan, reports, upload, whatsapp


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="StockSaathi API",
    version="1.0.0",
    description="Deterministic MSME inventory & demand intelligence backend.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router)
app.include_router(inventory_actions.router)
app.include_router(plan.router)
app.include_router(reports.router)
app.include_router(extras.router)
app.include_router(whatsapp.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
