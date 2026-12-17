from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from accounts.email_utils import send_candidate_welcome_email


class Command(BaseCommand):
    help = 'Sends a test SkillCraft.AI email via Gmail API.'

    def add_arguments(self, parser):
        parser.add_argument('--to', required=True, help='Recipient email address.')
        parser.add_argument('--name', default='Candidate', help='Recipient display name.')

    def handle(self, *args, **options):
        to_email = options['to'].strip()
        name = options['name'].strip()
        if '@' not in to_email:
            raise CommandError("Please provide a valid --to email address.")

        self.stdout.write(f"Using EMAIL_BACKEND: {settings.EMAIL_BACKEND}")
        ok = send_candidate_welcome_email(
            to_email=to_email,
            recipient_name=name,
            target_role='AI Software Engineer',
        )
        if ok:
            self.stdout.write(self.style.SUCCESS(f"Test email accepted by Gmail API for {to_email}"))
        else:
            raise CommandError(
                f"Failed to send test email to {to_email} via Gmail API. Check server/console logs for details."
            )
