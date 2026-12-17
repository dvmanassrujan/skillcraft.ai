import json
import logging
import os
from django.conf import settings

logger = logging.getLogger(__name__)


def parse_json_env(raw_value: str, var_name: str = '') -> dict:
    """
    Safely parses a JSON environment variable even if wrapped in outer quotes
    or containing escaped newlines from cloud secret dashboards (e.g. Render).
    """
    cleaned = (raw_value or '').strip()
    if not cleaned:
        return {}
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (cleaned.startswith("'") and cleaned.endswith("'")):
        cleaned = cleaned[1:-1].strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            if isinstance(parsed.get('private_key'), str):
                parsed['private_key'] = parsed['private_key'].replace('\\n', '\n')
            return parsed
    except json.JSONDecodeError:
        try:
            unescaped = cleaned.replace('\\n', '\n')
            parsed = json.loads(unescaped)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            if var_name:
                logger.error("%s is not valid JSON.", var_name)
    return {}


def get_gemini_client():
    """
    Creates a Google GenAI client compatible with both standard Google AI Studio keys
    (AIza...) and Google Cloud Vertex AI Express Mode keys (AQ....).
    """
    api_key = (getattr(settings, 'GEMINI_API_KEY', '') or os.getenv('GEMINI_API_KEY', '')).strip()
    if not api_key or api_key in {'your_gemini_api_key', 'placeholder'}:
        return None
    try:
        from google import genai
        use_vertex = (
            api_key.startswith('AQ.')
            or os.getenv('GOOGLE_GENAI_USE_VERTEXAI', '').strip().lower() in ('true', '1', 'yes')
        )
        if use_vertex:
            return genai.Client(api_key=api_key, vertexai=True)
        return genai.Client(api_key=api_key)
    except Exception as exc:
        logger.warning("Unable to initialize Gemini client: %s", type(exc).__name__)
        return None
