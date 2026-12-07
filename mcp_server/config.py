"""Where Life View is, read once at startup (ticket 168 D2)."""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

DEFAULT_API_URL = "http://127.0.0.1:8000"


@dataclass(frozen=True)
class Config:
    api_url: str
    web_url: str


def _http_url(name: str, value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError(f"{name} must be an http(s) URL, got {value!r}")
    return value.rstrip("/")


def load_config(environ: Mapping[str, str] = os.environ) -> Config:
    api_url = _http_url("LIFEVIEW_API_URL", environ.get("LIFEVIEW_API_URL", DEFAULT_API_URL))
    web_url = _http_url("LIFEVIEW_WEB_URL", environ.get("LIFEVIEW_WEB_URL", api_url))
    return Config(api_url=api_url, web_url=web_url)
