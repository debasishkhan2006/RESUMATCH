"""In-memory rate limiting and daily quota guards."""

import threading
from datetime import datetime, timezone

from fastapi import Request
from slowapi import Limiter

from app.config import get_settings
from app.errors import AppError, MSG_DAILY_LIMIT, MSG_RATE_LIMITED


def get_client_ip(request: Request) -> str:
    """Resolve real client IP behind Render's proxy headers."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first_ip = forwarded.split(",")[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


limiter = Limiter(key_func=get_client_ip)


class DailyQuotaGuard:
    """Thread-safe in-memory per-IP and global daily counters."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._date_key: str = ""
        self._global_count: int = 0
        self._ip_counts: dict[str, int] = {}

    def _today_key(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _reset_if_new_day(self) -> None:
        today = self._today_key()
        if self._date_key != today:
            self._date_key = today
            self._global_count = 0
            self._ip_counts.clear()

    def check_and_increment(self, ip: str) -> None:
        settings = get_settings()
        with self._lock:
            self._reset_if_new_day()
            if self._global_count >= settings.daily_analysis_cap:
                raise AppError("DAILY_LIMIT_REACHED", MSG_DAILY_LIMIT, status_code=429)
            ip_count = self._ip_counts.get(ip, 0)
            if ip_count >= settings.rate_limit_per_day_per_ip:
                raise AppError("RATE_LIMITED", MSG_RATE_LIMITED, status_code=429)
            self._global_count += 1
            self._ip_counts[ip] = ip_count + 1

    def reset(self) -> None:
        """Reset counters (useful for automated tests)."""
        with self._lock:
            self._date_key = ""
            self._global_count = 0
            self._ip_counts.clear()


daily_quota = DailyQuotaGuard()
