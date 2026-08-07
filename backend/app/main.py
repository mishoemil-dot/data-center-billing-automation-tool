"""FastAPI app entrypoint for the billing-efficiency backend (PRD-001)."""
from __future__ import annotations

import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router

load_dotenv()

app = FastAPI(title="Billing Efficiency Backend", version="0.1.0")

_PRODUCTION_ORIGIN = "https://data-center-billing-automation-tool.onrender.com"

_env_origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()]
cors_origins = list(dict.fromkeys([*_env_origins, _PRODUCTION_ORIGIN]))
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
