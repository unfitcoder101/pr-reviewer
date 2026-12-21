"""Settings for the web demo, read from environment variables only (names in ENV_VARS; render.yaml and docs/DEPLOY.md list the same names).

Secrets (GATEWAY_API_KEY, DEMO_BEARER_TOKEN) never appear in repr(), logs or responses. Bad values fail at startup, not at the first request."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

# name -> (default shown in docs, is it a secret)
ENV_VARS: dict[str, tuple[str, bool]] = {
    "REVIEWER_BACKEND": ("mock", False),
    "GATEWAY_URL": ("", False),
    "GATEWAY_API_KEY": ("", True),
    "DEMO_BEARER_TOKEN": ("", True),
    "ALLOWED_ORIGINS": ("", False),
    "MAX_DIFF_BYTES": ("60000", False),
    "MAX_DIFF_LINES": ("1500", False),
    "RATE_LIMIT_PER_MINUTE": ("10", False),
    "DAILY_REQUEST_CAP": ("500", False),
    "GATEWAY_TIMEOUT_SECONDS": ("45", False),
    "TRUST_PROXY": ("false", False),
    "PORT": ("8000", False),
}


@dataclass
class Settings:
    backend: str = "mock"
    gateway_url: str = ""
    gateway_api_key: str = field(default="", repr=False)
    bearer_token: str = field(default="", repr=False)
    allowed_origins: list[str] = field(default_factory=list)
    max_diff_bytes: int = 60_000
    max_diff_lines: int = 1500
    rate_limit_per_minute: int = 10
    daily_cap: int = 500
    gateway_timeout: float = 45.0
    trust_proxy: bool = False
    port: int = 8000

    @property
    def gateway_ready(self) -> bool:
        """Real-model mode is possible only when all three are set. Even then a request needs the bearer token."""
        return self.backend == "gateway" and bool(self.gateway_url) and bool(self.gateway_api_key)

    def secrets(self) -> list[str]:
        return [s for s in (self.gateway_api_key, self.bearer_token) if s]

    def public_view(self) -> dict:
        return {"backend": self.backend, "gateway_configured": self.gateway_ready, "max_diff_bytes": self.max_diff_bytes,
                "max_diff_lines": self.max_diff_lines, "rate_limit_per_minute": self.rate_limit_per_minute, "daily_cap": self.daily_cap}


def _int(env: Mapping[str, str], name: str, default: str, minimum: int = 1) -> int:
    raw = env.get(name, "").strip() or default
    try:
        v = int(raw)
    except ValueError as e:
        raise ValueError(f"{name} must be a whole number, got {raw!r}") from e
    if v < minimum:
        raise ValueError(f"{name} must be at least {minimum}, got {v}")
    return v


def load_settings(env: Mapping[str, str]) -> Settings:
    backend = env.get("REVIEWER_BACKEND", "").strip().lower() or "mock"
    if backend not in ("mock", "gateway"):
        raise ValueError(f"REVIEWER_BACKEND must be 'mock' or 'gateway', got {backend!r}")
    url = env.get("GATEWAY_URL", "").strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        raise ValueError("GATEWAY_URL must start with http:// or https://")
    origins = [o.strip().rstrip("/") for o in env.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if "*" in origins:
        raise ValueError("ALLOWED_ORIGINS must list exact origins; '*' is not accepted")
    try:
        timeout = float(env.get("GATEWAY_TIMEOUT_SECONDS", "").strip() or ENV_VARS["GATEWAY_TIMEOUT_SECONDS"][0])
    except ValueError as e:
        raise ValueError("GATEWAY_TIMEOUT_SECONDS must be a number") from e
    if timeout <= 0:
        raise ValueError("GATEWAY_TIMEOUT_SECONDS must be positive")
    return Settings(backend=backend, gateway_url=url, gateway_api_key=env.get("GATEWAY_API_KEY", "").strip(),
                    bearer_token=env.get("DEMO_BEARER_TOKEN", "").strip(), allowed_origins=origins,
                    max_diff_bytes=_int(env, "MAX_DIFF_BYTES", "60000"), max_diff_lines=_int(env, "MAX_DIFF_LINES", "1500"),
                    rate_limit_per_minute=_int(env, "RATE_LIMIT_PER_MINUTE", "10"), daily_cap=_int(env, "DAILY_REQUEST_CAP", "500"),
                    gateway_timeout=timeout, trust_proxy=env.get("TRUST_PROXY", "").strip().lower() in ("1", "true", "yes"),
                    port=_int(env, "PORT", "8000"))
