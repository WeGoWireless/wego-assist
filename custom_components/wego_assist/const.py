"""Constants for WeGo Assist."""

DOMAIN = "wego_assist"

CONF_LM_STUDIO_URL = "lm_studio_url"
CONF_MODEL = "model"
CONF_API_KEY = "api_key"
CONF_REQUEST_TIMEOUT = "request_timeout"
CONF_AI_TIMEOUT = "ai_timeout"
CONF_DEBUG_LOGGING = "debug_logging"

DEFAULT_LM_STUDIO_URL = "http://192.168.1.100:1234/v1"
DEFAULT_MODEL = "qwen/qwen3-8b"
DEFAULT_REQUEST_TIMEOUT = 30
DEFAULT_AI_TIMEOUT = 180
DEFAULT_DEBUG_LOGGING = False
