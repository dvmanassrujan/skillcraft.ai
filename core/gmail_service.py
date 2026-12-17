import base64
import json
import logging
import os
import urllib.parse
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path

import requests
from django.conf import settings
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials

logger = logging.getLogger(__name__)

GMAIL_SEND_SCOPE = 'https://www.googleapis.com/auth/gmail.send'
GMAIL_SCOPES = [
    GMAIL_SEND_SCOPE,
    'https://www.googleapis.com/auth/userinfo.email',
]
GMAIL_SEND_ENDPOINT = 'https://gmail.googleapis.com/gmail/v1/users/me/messages/send'
USERINFO_ENDPOINT = 'https://www.googleapis.com/oauth2/v2/userinfo'


def _resolve_path(path_value: str) -> Path:
    p = Path(path_value)
    if not p.is_absolute():
        p = Path(settings.BASE_DIR) / p
    return p


def load_gmail_client_config() -> dict:
    """
    Loads the Google OAuth 2.0 'installed' or 'web' client config from:
      1. GMAIL_CREDENTIALS_JSON environment variable
      2. settings.GMAIL_CREDENTIALS_FILE (defaults to gmail_credentials.json)
    Returns the inner client dictionary containing client_id, client_secret, etc.
    """
    raw_env = os.getenv('GMAIL_CREDENTIALS_JSON', '').strip()
    data = {}
    if raw_env:
        from .ai_client import parse_json_env
        data = parse_json_env(raw_env, 'GMAIL_CREDENTIALS_JSON')
    else:
        cred_file = getattr(settings, 'GMAIL_CREDENTIALS_FILE', str(Path(settings.BASE_DIR) / 'gmail_credentials.json'))
        cred_path = _resolve_path(cred_file)
        if cred_path.exists():
            try:
                data = json.loads(cred_path.read_text(encoding='utf-8'))
            except (OSError, json.JSONDecodeError):
                logger.error("Gmail OAuth credentials file is unreadable or invalid: %s", cred_path.name)

    if 'installed' in data:
        client_cfg = data['installed']
    elif 'web' in data:
        client_cfg = data['web']
    else:
        client_cfg = data

    env_client_id = os.getenv('GMAIL_CLIENT_ID', '').strip()
    env_client_secret = os.getenv('GMAIL_CLIENT_SECRET', '').strip()
    if env_client_id:
        client_cfg['client_id'] = env_client_id
    if env_client_secret:
        client_cfg['client_secret'] = env_client_secret

    if env_client_id and not env_client_secret:
        logger.warning("GMAIL_CLIENT_ID is set but GMAIL_CLIENT_SECRET is missing.")
    elif env_client_secret and not env_client_id:
        logger.warning("GMAIL_CLIENT_SECRET is set but GMAIL_CLIENT_ID is missing.")

    return client_cfg


def get_token_file_path() -> Path:
    token_file = getattr(settings, 'GMAIL_TOKEN_FILE', str(Path(settings.BASE_DIR) / 'gmail_token.json'))
    return _resolve_path(token_file)


def load_gmail_credentials() -> Credentials | None:
    """
    Loads authorized Google OAuth 2.0 Credentials for Gmail API sending and refreshes if expired.
    Validates that the granted token includes the required gmail.send scope.
    Never logs client secrets, access tokens, or refresh tokens.
    """
    client_cfg = load_gmail_client_config()
    token_path = get_token_file_path()
    candidates = []

    raw_token_env = os.getenv('GMAIL_TOKEN_JSON', '').strip()
    if raw_token_env:
        from .ai_client import parse_json_env
        parsed_tok = parse_json_env(raw_token_env, 'GMAIL_TOKEN_JSON')
        if parsed_tok:
            candidates.append(('GMAIL_TOKEN_JSON', parsed_tok, False))

    if token_path.exists():
        try:
            candidates.append(('GMAIL_TOKEN_FILE', json.loads(token_path.read_text(encoding='utf-8')), True))
        except (OSError, json.JSONDecodeError):
            logger.error("Failed to load Gmail token file %s.", token_path.name)

    refresh_token = os.getenv('GMAIL_REFRESH_TOKEN', '').strip()
    if refresh_token and client_cfg.get('client_id') and client_cfg.get('client_secret'):
        candidates.append(('GMAIL_REFRESH_TOKEN', {
            'refresh_token': refresh_token,
            'client_id': client_cfg['client_id'],
            'client_secret': client_cfg['client_secret'],
            'token_uri': client_cfg.get('token_uri', 'https://oauth2.googleapis.com/token'),
            'scopes': GMAIL_SCOPES,
        }, True))

    if not candidates:
        logger.error("Gmail API credentials are missing. Configure GMAIL_REFRESH_TOKEN or authorize_gmail.")
        return None

    for source, token_data, persist_refreshed in candidates:
        try:
            stored_scopes = token_data.get('scopes') or token_data.get('scope', '').split() or GMAIL_SCOPES
            creds = Credentials.from_authorized_user_info(token_data, scopes=stored_scopes)
        except Exception as e:
            logger.error("Failed to load Gmail credentials from %s: %s", source, type(e).__name__)
            continue

        granted_scopes = set(creds.scopes or stored_scopes)
        if GMAIL_SEND_SCOPE not in granted_scopes:
            logger.error(
                "Gmail OAuth credentials from %s lack required scope '%s'.",
                source,
                GMAIL_SEND_SCOPE,
            )
            continue

        if creds.valid:
            return creds

        if not creds.refresh_token:
            logger.error("Gmail OAuth credentials from %s are expired and have no refresh token.", source)
            continue

        try:
            creds.refresh(GoogleAuthRequest())
            if persist_refreshed:
                try:
                    save_gmail_token(creds)
                except OSError:
                    logger.warning("Could not persist refreshed Gmail OAuth token to %s.", token_path.name)
            return creds
        except Exception as e:
            logger.error(
                "Gmail OAuth refresh failed for %s: %s",
                source,
                _sanitize_oauth_error(e),
            )

    logger.error(
        "Gmail API credentials are unavailable or revoked. Re-authorize with authorize_gmail "
        "and grant the gmail.send scope."
    )
    return None


def _sanitize_oauth_error(exc: Exception) -> str:
    """Returns concise error summary without exposing tokens or secrets."""
    msg = str(exc)
    if 'deleted_client' in msg:
        return "deleted_client: Google Cloud OAuth client was deleted; upload fresh credentials JSON and re-authorize."
    if 'invalid_grant' in msg:
        return "invalid_grant: OAuth refresh token expired or revoked; re-authorize via authorize_gmail."
    if 'invalid_scope' in msg:
        return "invalid_scope: Token does not include gmail.send scope; re-authorize and grant Gmail Send permission."
    return f"{type(exc).__name__}: {msg[:200]}"


def save_gmail_token(creds: Credentials, sender_email: str = None) -> Path:
    """Persists OAuth2 token data (including expiry and granted scopes) to gmail_token.json."""
    token_path = get_token_file_path()
    payload = json.loads(creds.to_json())
    if sender_email:
        payload['sender_email'] = sender_email
    elif token_path.exists():
        try:
            existing = json.loads(token_path.read_text(encoding='utf-8'))
            if existing.get('sender_email'):
                payload['sender_email'] = existing['sender_email']
        except Exception:
            pass

    token_path.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    return token_path


def get_authorized_sender_email() -> str:
    """Returns the authorized Gmail address if stored in token or GMAIL_SENDER_EMAIL."""
    env_sender = getattr(settings, 'GMAIL_SENDER_EMAIL', '') or os.getenv('GMAIL_SENDER_EMAIL', '')
    if env_sender.strip():
        return env_sender.strip()

    token_path = get_token_file_path()
    if token_path.exists():
        try:
            data = json.loads(token_path.read_text(encoding='utf-8'))
            if data.get('sender_email'):
                return data['sender_email'].strip()
        except Exception:
            pass
    return ''


def build_oauth_authorization_url(redirect_uri: str, state: str = '') -> str:
    """Generates the Google OAuth 2.0 consent URL for Gmail sending."""
    client_cfg = load_gmail_client_config()
    if not client_cfg:
        raise RuntimeError("Missing gmail_credentials.json (Google OAuth 2.0 client configuration).")

    auth_uri = client_cfg.get('auth_uri', 'https://accounts.google.com/o/oauth2/auth')
    params = {
        'client_id': client_cfg['client_id'],
        'redirect_uri': redirect_uri,
        'response_type': 'code',
        'scope': ' '.join(GMAIL_SCOPES),
        'access_type': 'offline',
        'prompt': 'consent',
        'include_granted_scopes': 'true',
    }
    if state:
        params['state'] = state
    return f"{auth_uri}?{urllib.parse.urlencode(params)}"


def exchange_code_for_token(code: str, redirect_uri: str) -> tuple[Credentials, str]:
    """
    Exchanges an OAuth 2.0 authorization code for access + refresh tokens and persists gmail_token.json.
    Verifies that gmail.send scope was actually granted before saving.
    Returns (credentials, sender_email).
    """
    client_cfg = load_gmail_client_config()
    if not client_cfg:
        raise RuntimeError("Missing gmail_credentials.json (Google OAuth 2.0 client configuration).")

    token_uri = client_cfg.get('token_uri', 'https://oauth2.googleapis.com/token')
    resp = requests.post(
        token_uri,
        data={
            'code': code.strip(),
            'client_id': client_cfg['client_id'],
            'client_secret': client_cfg['client_secret'],
            'redirect_uri': redirect_uri,
            'grant_type': 'authorization_code',
        },
        timeout=15,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Google OAuth token exchange failed (HTTP {resp.status_code}).")

    token_data = resp.json()
    granted_scopes = token_data.get('scope', '').split()
    if GMAIL_SEND_SCOPE not in granted_scopes:
        raise RuntimeError(
            f"Google OAuth did not grant '{GMAIL_SEND_SCOPE}'. "
            "On the Google consent screen, please check the 'Send email on your behalf' permission box."
        )

    expires_in = int(token_data.get('expires_in', 3599))
    expiry = datetime.now(dt_timezone.utc).replace(tzinfo=None) + timedelta(seconds=max(expires_in - 60, 60))

    creds = Credentials(
        token=token_data.get('access_token'),
        refresh_token=token_data.get('refresh_token'),
        token_uri=token_uri,
        client_id=client_cfg['client_id'],
        client_secret=client_cfg['client_secret'],
        scopes=granted_scopes,
        expiry=expiry,
    )

    sender_email = ''
    try:
        info_resp = requests.get(
            USERINFO_ENDPOINT,
            headers={'Authorization': f"Bearer {creds.token}"},
            timeout=10,
        )
        if info_resp.status_code == 200:
            sender_email = info_resp.json().get('email', '')
    except Exception as e:
        logger.warning("Could not query Google userinfo email: %s", type(e).__name__)

    save_gmail_token(creds, sender_email=sender_email)
    return creds, sender_email


def send_raw_via_gmail_api(raw_mime_bytes: bytes, creds: Credentials = None) -> dict:
    """
    Sends RFC 2822 MIME message bytes via Google Gmail API v1 (users.messages.send).
    Validates that Gmail API returns an accepted message 'id' and raises RuntimeError on failure.
    """
    if creds is None:
        creds = load_gmail_credentials()
    if creds is None:
        raise RuntimeError(
            "Gmail OAuth 2.0 credentials are missing, expired, or lack gmail.send scope. "
            "Update gmail_credentials.json if needed and re-run authorize_gmail."
        )

    encoded_message = base64.urlsafe_b64encode(raw_mime_bytes).decode('ascii')
    timeout = getattr(settings, 'EMAIL_TIMEOUT', 10)
    response = requests.post(
        GMAIL_SEND_ENDPOINT,
        headers={
            'Authorization': f"Bearer {creds.token}",
            'Content-Type': 'application/json',
        },
        json={'raw': encoded_message},
        timeout=timeout,
    )
    if response.status_code not in (200, 201, 202):
        try:
            err_json = response.json().get('error', {})
            err_msg = err_json.get('message') or response.text[:200]
            err_status = err_json.get('status') or str(response.status_code)
        except Exception:
            err_msg = response.text[:200]
            err_status = str(response.status_code)
        raise RuntimeError(f"Gmail API rejected send (HTTP {response.status_code}, {err_status}): {err_msg}")

    data = response.json()
    message_id = data.get('id')
    if not message_id:
        raise RuntimeError("Gmail API response did not contain a message ID.")

    logger.info(
        "Gmail API accepted message: id=%s threadId=%s labels=%s",
        message_id,
        data.get('threadId', ''),
        data.get('labelIds', []),
    )
    return data
