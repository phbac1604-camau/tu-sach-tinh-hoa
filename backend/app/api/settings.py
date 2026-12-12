# -*- coding: utf-8 -*-
"""Settings & CostGuard Budget API."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.config import get_config
from backend.app.db import get_db
from backend.app.engines.cost_guard import CostGuard
from backend.app.models import Setting

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/budget")
def get_budget_and_settings(db: Session = Depends(get_db)) -> Dict[str, Any]:
    cfg = get_config()
    spend = CostGuard(db, cfg).get_spend_summary()
    rows = {s.key: s.value for s in db.query(Setting).all()}
    return {
        "cost_guard": spend,
        "runtime": cfg.masked_env_summary(),
        "settings": rows,
    }


class BudgetUpdateRequest(BaseModel):
    daily_cost_limit_usd: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    monthly_cost_limit_usd: Optional[float] = Field(default=None, ge=0.0, le=10000.0)
    max_books_per_run: Optional[int] = Field(default=None, ge=1, le=50)
    azure_speech_enabled: Optional[bool] = None


@router.put("/budget")
def update_budget_settings(body: BudgetUpdateRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    updates = {
        "daily_cost_limit_usd": (str(body.daily_cost_limit_usd), "float") if body.daily_cost_limit_usd is not None else None,
        "monthly_cost_limit_usd": (str(body.monthly_cost_limit_usd), "float") if body.monthly_cost_limit_usd is not None else None,
        "max_books_per_run": (str(body.max_books_per_run), "int") if body.max_books_per_run is not None else None,
        "azure_speech_enabled": (str(body.azure_speech_enabled).lower(), "bool") if body.azure_speech_enabled is not None else None,
    }
    for k, pair in updates.items():
        if pair is None:
            continue
        val, vtype = pair
        row = db.get(Setting, k)
        if row is None:
            db.add(Setting(key=k, value=val, value_type=vtype))
        else:
            row.value = val
    db.commit()
    return get_budget_and_settings(db)


@router.post("/session")
def init_browser_session(response: Response) -> Dict[str, Any]:
    """Sets HttpOnly session cookie for authorized local UI audio playback."""
    cfg = get_config()
    response.set_cookie(
        key="ts_session",
        value=cfg.api_auth_token,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"authenticated": True}
