"""FastAPI app entrypoint for the billing-efficiency backend (PRD-001)."""
from __future__ import annotations

from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(title="Billing Efficiency Backend", version="0.1.0")
app.include_router(router)
