import hmac
import hashlib
import re


def normalize_phone_number(value, country_code="91"):
    raw = str(value or "").strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return ""
    country = re.sub(r"\D", "", str(country_code or ""))
    if raw.startswith("+"):
        return digits if 8 <= len(digits) <= 15 else ""
    if country and digits.startswith(country) and len(digits) > len(country):
        return digits
    if len(digits) == 10 and country:
        return country + digits
    return digits if 8 <= len(digits) <= 15 else ""


def is_valid_phone_number(value, country_code="91"):
    normalized = normalize_phone_number(value, country_code)
    return bool(normalized and 8 <= len(normalized) <= 15)


def validate_template_parameters(parameters):
    if parameters is None:
        return []
    if not isinstance(parameters, (list, tuple)):
        raise ValueError("Template parameters must be a list.")
    return [str(value) for value in parameters]


def validate_webhook_signature(raw_body, signature, app_secret):
    if not raw_body or not signature or not app_secret:
        return False
    expected = "sha256=" + hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
