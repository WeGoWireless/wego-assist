"""Shared local OpenAI-compatible API client. Never log credentials or bodies."""
import json
from urllib.parse import urlsplit

import aiohttp

from .const import CONF_API_KEY, CONF_LM_STUDIO_URL, DEFAULT_LM_STUDIO_URL


class APIError(Exception):
    """Sanitized API request error."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def entry_settings(entry):
    """Options override initial config data, including an explicitly cleared key."""
    return {**entry.data, **entry.options}


def normalize_url(value):
    """Require an explicit HTTP(S) API base, not credentials or arbitrary URLs."""
    if not isinstance(value, str):
        raise ValueError("Invalid API base URL")
    url = value.strip().rstrip("/")
    if not url or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url) or "\\" in url:
        raise ValueError("Invalid API base URL")
    parts = urlsplit(url)
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username is not None or parts.password is not None
            or parts.query or parts.fragment or "?" in url or "#" in url):
        raise ValueError("Invalid API base URL")
    if parts.port is not None and not 1 <= parts.port <= 65535:
        raise ValueError("Invalid API port")
    return url


def normalize_token(value):
    """Accept ordinary bearer tokens, never embedded whitespace or controls."""
    if not isinstance(value, str):
        raise ValueError("Invalid API key")
    token = value.strip()
    if len(token) > 4096 or any(not 33 <= ord(c) <= 126 for c in token):
        raise ValueError("Invalid API key")
    return token


def connection_settings(previous, submitted):
    """Never silently forward a saved key to a different API endpoint."""
    url = normalize_url(submitted[CONF_LM_STUDIO_URL])
    key = normalize_token(submitted.get(CONF_API_KEY, ""))
    try:
        old_url = normalize_url(previous.get(CONF_LM_STUDIO_URL, DEFAULT_LM_STUDIO_URL))
    except ValueError:
        old_url = None
    if not key and not submitted.get("clear_api_key", False) and url == old_url:
        key = normalize_token(previous.get(CONF_API_KEY, ""))
    return {CONF_LM_STUDIO_URL: url, CONF_API_KEY: key}


def auth_headers(settings):
    token = normalize_token(settings.get(CONF_API_KEY, ""))
    return {"Authorization": f"Bearer {token}"} if token else {}


async def request_json(session, method, url, settings, timeout, payload=None):
    """Make a direct request; redirects cannot carry credentials to another host."""
    try:
        kwargs = {
            "headers": auth_headers(settings),
            "timeout": aiohttp.ClientTimeout(total=timeout),
            "allow_redirects": False,
        }
        if payload is not None:
            kwargs["json"] = payload
        async with session.request(method, url, **kwargs) as response:
            if not 200 <= response.status < 300:
                raise APIError(f"AI server returned HTTP {response.status}", response.status)
            # Avoid retaining arbitrarily large malformed responses.
            data = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                if len(data) + len(chunk) > 4 * 1024 * 1024:
                    raise APIError("AI server response exceeds 4 MiB")
                data.extend(chunk)
            result = json.loads(data)
            if not isinstance(result, dict):
                raise APIError("AI server response is not a JSON object")
            return result
    except APIError:
        raise
    except (aiohttp.ClientError, TimeoutError, ValueError, UnicodeError):
        raise APIError("Unable to communicate with AI server") from None


def model_ids(payload):
    """Return unique usable model identifiers in server order."""
    rows = payload.get("data")
    if not isinstance(rows, list):
        raise APIError("Invalid model list")
    return list(dict.fromkeys(row["id"] for row in rows
                              if isinstance(row, dict) and isinstance(row.get("id"), str)
                              and row["id"] and len(row["id"]) <= 512))


def select_model(settings, models):
    """Respect explicit selection, preserving fallback for old unconfigured entries."""
    from .const import CONF_MODEL, DEFAULT_MODEL
    chosen = settings.get(CONF_MODEL)
    if chosen:
        return chosen if chosen in models else None
    return DEFAULT_MODEL if DEFAULT_MODEL in models else (models[0] if models else None)
