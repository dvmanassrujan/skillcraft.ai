import logging
from django.core.mail.backends.base import BaseEmailBackend

from .gmail_service import (
    get_authorized_sender_email,
    load_gmail_credentials,
    send_raw_via_gmail_api,
)

logger = logging.getLogger(__name__)


class GmailOAuth2EmailBackend(BaseEmailBackend):
    """
    Django Email Backend strictly powered by Google Gmail API OAuth 2.0.
    Never silently falls back to console/dummy output; records Gmail API message IDs
    and raises/reports failures accurately when fail_silently is False.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.last_results = []

    def send_messages(self, email_messages):
        self.last_results = []
        if not email_messages:
            return 0

        creds = load_gmail_credentials()
        if creds is None:
            err = (
                "Gmail API OAuth credentials are missing, revoked, or lack gmail.send scope. "
                "Cannot send email via Gmail API."
            )
            logger.error(err)
            if not self.fail_silently:
                raise RuntimeError(err)
            return 0

        sent_count = 0
        authorized_sender = get_authorized_sender_email()

        for email_message in email_messages:
            try:
                if authorized_sender and authorized_sender.lower() not in (email_message.from_email or '').lower():
                    email_message.from_email = f"SkillCraft.AI <{authorized_sender}>"

                raw_bytes = email_message.message().as_bytes()
                result = send_raw_via_gmail_api(raw_bytes, creds=creds)
                message_id = result.get('id', '')
                self.last_results.append({
                    'recipients': list(email_message.recipients()),
                    'message_id': message_id,
                    'thread_id': result.get('threadId', ''),
                    'status': 'SENT',
                })
                sent_count += 1
            except Exception as exc:
                logger.error(
                    "Gmail API delivery failed for %s: %s",
                    email_message.recipients(),
                    exc,
                )
                self.last_results.append({
                    'recipients': list(email_message.recipients()),
                    'message_id': '',
                    'status': 'FAILED',
                    'error': str(exc),
                })
                if not self.fail_silently:
                    raise
        return sent_count
