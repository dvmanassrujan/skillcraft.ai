from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from accounts.email_utils import send_live_class_notification
from core.automation import N8nAutomationService
from enrollments.models import Enrollment
from live_classes.models import ClassReminderDispatch, LiveClass


class Command(BaseCommand):
    help = 'Dispatches deduplicated email + WhatsApp (n8n) reminders for upcoming live classes within lookahead window.'

    def add_arguments(self, parser):
        parser.add_argument('--window-minutes', type=int, default=60, help='Lookahead minutes from now (default: 60)')

    def handle(self, *args, **options):
        window_mins = max(5, min(1440, int(options.get('window_minutes', 60))))
        now = timezone.now()
        horizon = now + timedelta(minutes=window_mins)
        classes = (
            LiveClass.objects.filter(
                scheduled_start_time__gte=now,
                scheduled_start_time__lte=horizon,
                status__in=[LiveClass.Status.UPCOMING, LiveClass.Status.RESCHEDULED],
            )
            .select_related('course', 'trainer')
        )

        total_sent = 0
        for lc in classes:
            enrolled = Enrollment.objects.filter(course=lc.course, is_active=True).select_related('user')
            class_sent = 0
            wa_recipients = []
            for enr in enrolled:
                student_window = getattr(enr.user, 'reminder_minutes_before', 30) or 30
                _, created = ClassReminderDispatch.objects.get_or_create(
                    live_class=lc,
                    student=enr.user,
                    reminder_window_minutes=student_window,
                )
                if not created:
                    continue
                if send_live_class_notification(enr.user, lc, action='reminder'):
                    class_sent += 1
                    if enr.user.effective_whatsapp_number:
                        wa_recipients.append({
                            'email': enr.user.email,
                            'name': enr.user.get_full_name() or enr.user.username,
                            'whatsapp_number': enr.user.effective_whatsapp_number,
                        })
            if class_sent > 0:
                total_sent += class_sent
                N8nAutomationService.emit(
                    'live_class.reminder',
                    f"live_class_cron:{lc.id}:{now.strftime('%Y%m%d%H')}",
                    {
                        'live_class_id': lc.id,
                        'title': lc.title,
                        'course_title': lc.course.title,
                        'scheduled_start_time': lc.scheduled_start_time.isoformat(),
                        'trainer_whatsapp': lc.trainer.effective_whatsapp_number if lc.trainer else '',
                        'sent_count': class_sent,
                        'recipients': wa_recipients,
                    },
                )
        self.stdout.write(self.style.SUCCESS(f"Dispatched {total_sent} scheduled live class reminder(s)."))
