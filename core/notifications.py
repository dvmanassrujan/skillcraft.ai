import html
import logging
from django.contrib.auth import get_user_model
from accounts.email_utils import send_email_detailed, _render_branded_card
from enrollments.models import Enrollment
from .models import Notification

logger = logging.getLogger(__name__)
User = get_user_model()


class NotificationService:
    """
    Centralized Notification & Transactional Email Dispatcher with graceful failure handling.
    """

    @classmethod
    def notify(
        cls,
        user,
        category: str,
        title: str,
        message: str,
        action_url: str = '',
        send_email: bool = False,
        created_by=None,
    ) -> Notification:
        notif = Notification.objects.create(
            user=user,
            category=category,
            title=title[:200],
            message=message,
            action_url=action_url[:300] if action_url else '',
            created_by=created_by,
        )

        if send_email and getattr(user, 'email', ''):
            body_html = (
                f"<p style='color:#E2E8F0; line-height:1.6;'>{html.escape(message)}</p>"
                + (
                    f"<p style='margin-top:16px;'><a href='{html.escape(action_url)}' style='color:#60A5FA;'>Open in SkillCraft.AI &rarr;</a></p>"
                    if action_url and action_url.startswith('http')
                    else ""
                )
            )
            html_content = _render_branded_card(title, category.replace('_', ' ').title(), body_html)
            try:
                res = send_email_detailed(
                    subject=f"[SkillCraft.AI] {title}",
                    text_content=f"{title}\n\n{message}",
                    html_content=html_content,
                    to_email=user.email,
                )
                notif.email_sent = bool(res.get('sent'))
                notif.email_error = '' if notif.email_sent else (res.get('error') or 'Delivery failed')
            except Exception as exc:
                logger.exception("Notification email error for %s", user.email)
                notif.email_sent = False
                notif.email_error = str(exc)
            notif.save(update_fields=['email_sent', 'email_error'])

        return notif

    @classmethod
    def broadcast_announcement(
        cls,
        title: str,
        message: str,
        category: str = Notification.Category.ANNOUNCEMENT,
        audience: str = 'ALL_STUDENTS',
        course=None,
        action_url: str = '',
        send_email: bool = False,
        send_whatsapp: bool = False,
        sender=None,
    ) -> int:
        if course is not None:
            user_ids = Enrollment.objects.filter(course=course, is_active=True).values_list('user_id', flat=True)
            recipients = User.objects.filter(id__in=user_ids, is_active=True)
        elif audience == 'ALL_USERS':
            recipients = User.objects.filter(is_active=True)
        else:
            recipients = User.objects.filter(role=User.Role.STUDENT, is_active=True)

        count = 0
        wa_recipients = []
        for recipient in recipients:
            cls.notify(
                user=recipient,
                category=category,
                title=title,
                message=message,
                action_url=action_url,
                send_email=send_email,
                created_by=sender,
            )
            wa_num = getattr(recipient, 'effective_whatsapp_number', '')
            if send_whatsapp and wa_num:
                wa_recipients.append({
                    'user_id': recipient.id,
                    'name': recipient.get_full_name() or recipient.username,
                    'email': recipient.email,
                    'whatsapp_number': wa_num,
                })
            count += 1

        if send_whatsapp and wa_recipients:
            from django.utils import timezone
            from core.automation import N8nAutomationService
            N8nAutomationService.emit(
                'announcement.whatsapp_broadcast',
                f"announcement_wa:{category}:{int(timezone.now().timestamp())}:{len(wa_recipients)}",
                {
                    'title': title[:200],
                    'message': message[:1000],
                    'category': category,
                    'action_url': action_url[:300] if action_url else '',
                    'course_title': course.title if course else '',
                    'sender_email': getattr(sender, 'email', ''),
                    'recipients_count': len(wa_recipients),
                    'recipients': wa_recipients,
                },
            )
        return count
