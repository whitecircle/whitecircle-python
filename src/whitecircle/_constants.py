import httpx2

API_VERSION = "2026-06-01"
API_VERSION_HEADER = "whitecircle-version"

REGION_BASE_URLS = {
    "eu": "https://eu.whitecircle.com",
    "us": "https://us.whitecircle.com",
}

# The server never routes by key; this is only the fallback when no region or base URL is given.
KEY_PREFIX_REGIONS = {
    "wceu-": "eu",
    "wceu_ag_": "eu",
    "wc-": "us",
    "wc_ag_": "us",
}

DEFAULT_TIMEOUT = httpx2.Timeout(timeout=60.0, connect=5.0)
DEFAULT_MAX_RETRIES = 2
DEFAULT_CONNECTION_LIMITS = httpx2.Limits(max_connections=100, max_keepalive_connections=20)

INITIAL_RETRY_DELAY = 0.5
MAX_RETRY_DELAY = 8.0
# The API rate-limits per wall-clock second, so a sooner retry lands in the same window.
MIN_RATE_LIMIT_RETRY_DELAY = 1.0

ENV_API_KEY = "WHITECIRCLE_API_KEY"
ENV_ENVIRONMENT_ID = "WHITECIRCLE_ENVIRONMENT_ID"
ENV_REGION = "WHITECIRCLE_REGION"
ENV_BASE_URL = "WHITECIRCLE_BASE_URL"
ENV_LOG = "WHITECIRCLE_LOG"
ENV_WEBHOOK_SECRET = "WHITECIRCLE_WEBHOOK_SECRET"
