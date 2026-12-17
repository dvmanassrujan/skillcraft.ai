import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class WhatsAppIntegrationError(Exception):
    pass


class WhatsAppConfigurationError(WhatsAppIntegrationError):
    pass


class WhatsAppAPIError(WhatsAppIntegrationError):
    def __init__(self, message, status_code=None, error_code="", response=None):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.response = response


def is_cloud_api_enabled() -> bool:
    """Return True only when Meta Cloud API mode is explicitly enabled."""
    integration_type = (getattr(settings, "WHATSAPP_INTEGRATION_TYPE", "click_to_chat") or "").strip().lower()
    return (
        bool(getattr(settings, "WHATSAPP_ENABLED", False))
        and bool(getattr(settings, "WHATSAPP_CLOUD_API_ENABLED", False))
        and integration_type == "cloud_api"
    )


class WhatsAppCloudClient:
    def __init__(self):
        self.enabled = is_cloud_api_enabled()
        self.access_token = getattr(settings, "WHATSAPP_ACCESS_TOKEN", "")
        self.phone_number_id = getattr(settings, "WHATSAPP_PHONE_NUMBER_ID", "")
        self.business_account_id = getattr(settings, "WHATSAPP_BUSINESS_ACCOUNT_ID", "")
        self.api_version = getattr(settings, "WHATSAPP_API_VERSION", "").strip("/")
        self.timeout = int(getattr(settings, "WHATSAPP_API_TIMEOUT", 30))

    def validate_configuration(self, require_phone=True, require_business_account=False):
        if not self.enabled:
            raise WhatsAppConfigurationError("WhatsApp Cloud API is disabled.")
        missing = []
        if not self.access_token:
            missing.append("WHATSAPP_ACCESS_TOKEN")
        if not self.api_version:
            missing.append("WHATSAPP_API_VERSION")
        if require_phone and not self.phone_number_id:
            missing.append("WHATSAPP_PHONE_NUMBER_ID")
        if require_business_account and not self.business_account_id:
            missing.append("WHATSAPP_BUSINESS_ACCOUNT_ID")
        if missing:
            raise WhatsAppConfigurationError(
                "Missing WhatsApp configuration: " + ", ".join(missing)
            )

    def _url(self, path):
        return f"https://graph.facebook.com/{self.api_version}/{path.lstrip('/')}"

    def _request(self, method, path, payload=None, retry_get=True):
        self.validate_configuration(
            require_phone=path.startswith(self.phone_number_id),
            require_business_account=self.business_account_id and path.startswith(self.business_account_id),
        )
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        attempts = 3 if method.upper() == "GET" and retry_get else 1
        last_error = None

        for attempt in range(attempts):
            try:
                response = requests.request(
                    method=method.upper(),
                    url=self._url(path),
                    headers=headers,
                    json=payload,
                    timeout=self.timeout,
                )
                try:
                    response_data = response.json()
                except ValueError as exc:
                    raise WhatsAppAPIError(
                        "Meta returned a non-JSON response.",
                        status_code=response.status_code,
                    ) from exc

                if not response.ok:
                    error = response_data.get("error", {}) if isinstance(response_data, dict) else {}
                    raise WhatsAppAPIError(
                        error.get("message", "Meta WhatsApp API request failed."),
                        status_code=response.status_code,
                        error_code=str(error.get("code", "")),
                        response=response_data,
                    )
                if not isinstance(response_data, dict):
                    raise WhatsAppAPIError("Meta returned an invalid JSON response.")
                return response_data
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_error = exc
                if attempt + 1 >= attempts:
                    break
                logger.warning("Transient WhatsApp Graph API network error (attempt %s)", attempt + 1)

        raise WhatsAppAPIError(
            "Meta WhatsApp API request timed out or could not connect.",
            response={"network_error": str(last_error) if last_error else ""},
        )

    def send_template(self, recipient, template_name, parameters, language="en"):
        self.validate_configuration()
        components = []
        if parameters:
            components.append(
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": str(value)} for value in parameters],
                }
            )
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": language},
                "components": components,
            },
        }
        response = self._request("POST", f"{self.phone_number_id}/messages", payload)
        messages = response.get("messages")
        if not isinstance(messages, list) or not messages or not messages[0].get("id"):
            raise WhatsAppAPIError("Meta response did not contain a message ID.", response=response)
        return response

    def send_text(self, recipient, text):
        self.validate_configuration()
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": "text",
            "text": {"preview_url": False, "body": text},
        }
        response = self._request("POST", f"{self.phone_number_id}/messages", payload)
        messages = response.get("messages")
        if not isinstance(messages, list) or not messages or not messages[0].get("id"):
            raise WhatsAppAPIError("Meta response did not contain a message ID.", response=response)
        return response

    def get_phone_number_details(self):
        self.validate_configuration()
        fields = (
            "id,display_phone_number,verified_name,quality_rating,"
            "code_verification_status,name_status"
        )
        return self._request("GET", f"{self.phone_number_id}?fields={fields}")

    def get_business_phone_numbers(self):
        self.validate_configuration(require_business_account=True)
        fields = (
            "id,display_phone_number,verified_name,quality_rating,"
            "code_verification_status,name_status"
        )
        return self._request("GET", f"{self.business_account_id}/phone_numbers?fields={fields}")
