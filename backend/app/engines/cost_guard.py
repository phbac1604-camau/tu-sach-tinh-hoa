# -*- coding: utf-8 -*-
"""Cost Guard: token accounting, OCR metering, checksum cache, daily/monthly caps."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.config import AppConfig, get_config
from backend.app.constants import MODEL_PRICING_USD_PER_1M, OCR_COST_PER_PAGE_USD
from backend.app.models import JobLog, Setting, Summary

VN_TZ = timezone(timedelta(hours=7))


class BudgetExceededError(RuntimeError):
    """Raised when daily or monthly API cost limit has been reached."""


def estimate_cost_usd(
    model_name: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    ocr_pages: int = 0,
) -> float:
    model_key = (model_name or "").split("/")[-1].lower()
    pricing = MODEL_PRICING_USD_PER_1M.get(model_key)
    if pricing is None:
        for known, p in MODEL_PRICING_USD_PER_1M.items():
            if known != "default" and known in model_key:
                pricing = p
                break
    if pricing is None:
        pricing = MODEL_PRICING_USD_PER_1M["default"]

    token_cost = (max(0, input_tokens) / 1_000_000.0) * pricing["input"] + (
        max(0, output_tokens) / 1_000_000.0
    ) * pricing["output"]
    ocr_cost = max(0, ocr_pages) * OCR_COST_PER_PAGE_USD
    return round(token_cost + ocr_cost, 6)


class CostGuard:
    """Tracks token/OCR cost in job_logs, checks cache, and enforces hard caps."""

    def __init__(self, session: Session, cfg: Optional[AppConfig] = None) -> None:
        self.session = session
        self.cfg = cfg or get_config()

    def _setting_float(self, key: str, default: float) -> float:
        row = self.session.get(Setting, key)
        if row and row.value:
            try:
                return float(row.value)
            except ValueError:
                pass
        return default

    def get_limits(self) -> Dict[str, float]:
        return {
            "daily_limit_usd": self._setting_float("daily_cost_limit_usd", self.cfg.daily_cost_limit_usd),
            "monthly_limit_usd": self._setting_float("monthly_cost_limit_usd", self.cfg.monthly_cost_limit_usd),
        }

    def get_spend_summary(self, now: Optional[datetime] = None) -> Dict[str, Any]:
        now_vn = (now or datetime.now(timezone.utc)).astimezone(VN_TZ)
        day_start_utc = now_vn.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        month_start_utc = now_vn.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)

        def _agg(since: Optional[datetime]) -> Dict[str, float]:
            stmt = select(
                func.coalesce(func.sum(JobLog.cost_usd), 0.0),
                func.coalesce(func.sum(JobLog.input_tokens), 0),
                func.coalesce(func.sum(JobLog.output_tokens), 0),
                func.coalesce(func.sum(JobLog.api_calls), 0),
                func.coalesce(func.sum(JobLog.ocr_pages), 0),
            )
            if since is not None:
                stmt = stmt.where(JobLog.created_at >= since)
            cost, in_tok, out_tok, calls, ocr = self.session.execute(stmt).one()
            return {
                "cost_usd": round(float(cost or 0.0), 6),
                "input_tokens": int(in_tok or 0),
                "output_tokens": int(out_tok or 0),
                "api_calls": int(calls or 0),
                "ocr_pages": int(ocr or 0),
            }

        daily = _agg(day_start_utc)
        monthly = _agg(month_start_utc)
        total = _agg(None)
        limits = self.get_limits()
        return {
            "daily": daily,
            "monthly": monthly,
            "all_time": total,
            "limits": limits,
            "daily_remaining_usd": max(0.0, round(limits["daily_limit_usd"] - daily["cost_usd"], 6)),
            "monthly_remaining_usd": max(0.0, round(limits["monthly_limit_usd"] - monthly["cost_usd"], 6)),
            "budget_ok": daily["cost_usd"] < limits["daily_limit_usd"]
            and monthly["cost_usd"] < limits["monthly_limit_usd"],
        }

    def assert_within_budget(self, now: Optional[datetime] = None) -> Dict[str, Any]:
        summary = self.get_spend_summary(now=now)
        daily_cost = summary["daily"]["cost_usd"]
        monthly_cost = summary["monthly"]["cost_usd"]
        daily_limit = summary["limits"]["daily_limit_usd"]
        monthly_limit = summary["limits"]["monthly_limit_usd"]

        if daily_cost >= daily_limit:
            raise BudgetExceededError(
                f"Đã chạm hạn mức chi phí NGÀY ({daily_cost:.4f} USD >= {daily_limit:.2f} USD). Tự động tạm dừng job mới."
            )
        if monthly_cost >= monthly_limit:
            raise BudgetExceededError(
                f"Đã chạm hạn mức chi phí THÁNG ({monthly_cost:.4f} USD >= {monthly_limit:.2f} USD). Tự động tạm dừng job mới."
            )
        return summary

    def find_cached_summary(
        self,
        book_id: str,
        content_checksum: str,
        model_name: str,
        prompt_version: str,
        config_hash: str,
    ) -> Optional[Summary]:
        if not content_checksum:
            return None
        stmt = (
            select(Summary)
            .where(
                Summary.book_id == book_id,
                Summary.content_checksum == content_checksum,
                Summary.model_name == model_name,
                Summary.prompt_version == prompt_version,
                Summary.config_hash == config_hash,
                Summary.is_verified.is_(True),
            )
            .order_by(Summary.created_at.desc())
            .limit(1)
        )
        return self.session.execute(stmt).scalars().first()

    def record_usage(
        self,
        *,
        job_id: Optional[str],
        book_id: Optional[str],
        stage: str,
        message: str,
        level: str = "INFO",
        input_tokens: int = 0,
        output_tokens: int = 0,
        api_calls: int = 0,
        ocr_pages: int = 0,
        model_name: Optional[str] = None,
        cost_override_usd: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> JobLog:
        cost = (
            float(cost_override_usd)
            if cost_override_usd is not None
            else estimate_cost_usd(
                model_name or self.cfg.gemini_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                ocr_pages=ocr_pages,
            )
        )
        entry = JobLog(
            job_id=job_id,
            book_id=book_id,
            stage=stage,
            level=level,
            message=message,
            input_tokens=max(0, int(input_tokens)),
            output_tokens=max(0, int(output_tokens)),
            api_calls=max(0, int(api_calls)),
            ocr_pages=max(0, int(ocr_pages)),
            cost_usd=cost,
            metadata_json=metadata or {},
        )
        self.session.add(entry)
        self.session.flush()
        return entry
