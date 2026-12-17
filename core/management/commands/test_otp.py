from django.core.management.base import BaseCommand, CommandError
from accounts.email_utils import issue_and_send_otp


class Command(BaseCommand):
    help = 'Generates a real 6-digit EmailOTPVerification and sends it via Gmail API.'

    def add_arguments(self, parser):
        parser.add_argument('--to', required=True, help='Recipient email address.')
        parser.add_argument('--name', default='Candidate', help='Recipient display name.')

    def handle(self, *args, **options):
        to_email = options['to'].strip().lower()
        name = options['name'].strip()
        if '@' not in to_email:
            raise CommandError("Please provide a valid --to email address.")

        result = issue_and_send_otp(email=to_email, recipient_name=name)
        if result['sent']:
            self.stdout.write(self.style.SUCCESS(
                f"OTP email delivered via Gmail API to {to_email} | message_id={result['message_id'] or 'N/A'}"
            ))
        else:
            raise CommandError(f"OTP email delivery failed for {to_email}: {result['error']}")
