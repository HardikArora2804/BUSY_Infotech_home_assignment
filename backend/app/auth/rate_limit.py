from collections import defaultdict, deque
from datetime import datetime, timedelta

from fastapi import Request

from app.config import get_settings
from app.errors import DomainError


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_client_ip(request: Request) -> str:
    # Behind Render's single reverse proxy in prod, the rightmost hop is proxy-appended.
    if get_settings().env == "prod":
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class LoginRateLimiter:
    """Per-instance in-memory sliding window limiter keyed by (ip, email)."""

    def __init__(self, max_attempts: int = 5, window: timedelta = timedelta(minutes=5)) -> None:
        self.max_attempts = max_attempts
        self.window = window
        self._failures: dict[tuple[str, str], deque[datetime]] = defaultdict(deque)

    def _prune(self, key: tuple[str, str], now: datetime) -> deque[datetime]:
        cutoff = now - self.window
        attempts = self._failures[key]
        while attempts and attempts[0] <= cutoff:
            attempts.popleft()
        if not attempts:
            self._failures.pop(key, None)
        return attempts

    def check(self, ip: str, email: str, now: datetime) -> None:
        key = (ip, normalize_email(email))
        attempts = self._prune(key, now)
        if len(attempts) >= self.max_attempts:
            raise DomainError(
                code="RATE_LIMITED",
                message="Too many failed login attempts. Please try again in a few minutes.",
                http_status=429,
            )

    def record_failure(self, ip: str, email: str, now: datetime) -> None:
        key = (ip, normalize_email(email))
        attempts = self._prune(key, now)
        attempts.append(now)
        self._failures[key] = attempts

    def reset(self, ip: str, email: str) -> None:
        self._failures.pop((ip, normalize_email(email)), None)

    def clear_all(self) -> None:
        self._failures.clear()


login_rate_limiter = LoginRateLimiter()
