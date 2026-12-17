from django.core.management.base import BaseCommand, CommandError

from accounts.email_utils import send_email_detailed
from core.gmail_service import GMAIL_SEND_SCOPE, load_gmail_credentials


class Command(BaseCommand):
    help = "Verifies Gmail OAuth credentials and sends a test email via Gmail API."

    def add_arguments(self, parser):
        parser.add_argument("--to", required=True, help="Recipient email address.")

    def handle(self, *args, **options):
        recipient = options["to"].strip().lower()
        if "@" not in recipient:
            raise CommandError("Provide a valid --to email address.")

        creds = load_gmail_credentials()
        if creds is None:
            raise CommandError(
                "Gmail OAuth is unavailable. Re-authorize with authorize_gmail "
                "and grant gmail.send."
            )
        if GMAIL_SEND_SCOPE not in set(creds.scopes or []):
            raise CommandError(
                f"Gmail OAuth credentials lack required scope: {GMAIL_SEND_SCOPE}"
            )

        result = send_email_detailed(
            subject="SkillCraft.AI Gmail API Connection Test",
            text_content="Gmail API OAuth connection and email delivery succeeded.",
            html_content="<p>Gmail API OAuth connection and email delivery succeeded.</p>",
            to_email=recipient,
        )
        if not result["sent"]:
            raise CommandError(f"Gmail API test delivery failed: {result['error']}")

        self.stdout.write(
            self.style.SUCCESS(
                f"Gmail API connection verified; test email accepted "
                f"(message_id={result['message_id'] or 'N/A'})."
            )
        )
