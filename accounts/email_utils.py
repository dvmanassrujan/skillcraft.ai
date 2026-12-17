import html
import logging
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.utils import timezone

logger = logging.getLogger(__name__)


def send_email_detailed(subject: str, text_content: str, html_content: str, to_email: str) -> dict:
    """
    Dispatches a multipart email via Django's configured EMAIL_BACKEND
    (core.email_backend.GmailOAuth2EmailBackend in runtime, locmem in unit tests).

    Returns:
        {'sent': bool, 'message_id': str, 'error': str}
    Never returns sent=True unless the backend confirmed delivery.
    """
    clean_email = (to_email or '').strip().lower()
    if not clean_email or '@' not in clean_email:
        return {'sent': False, 'message_id': '', 'error': 'Invalid recipient email address.'}

    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'SkillCraft.AI <SkillCraftAIHub@gmail.com>')
    try:
        conn = get_connection(fail_silently=False)
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=from_email,
            to=[clean_email],
            connection=conn,
        )
        msg.attach_alternative(html_content, "text/html")
        sent_count = msg.send(fail_silently=False)

        message_id = ''
        if hasattr(conn, 'last_results') and conn.last_results:
            first_result = conn.last_results[0]
            if first_result.get('status') != 'SENT' or not first_result.get('message_id'):
                err = first_result.get('error') or 'Gmail API did not return a message ID.'
                logger.error("Gmail API rejected email '%s' to %s: %s", subject, clean_email, err)
                return {'sent': False, 'message_id': '', 'error': err}
            message_id = first_result['message_id']

        if sent_count != 1:
            err = f"Email backend returned sent_count={sent_count}"
            logger.error("Email '%s' to %s failed: %s", subject, clean_email, err)
            return {'sent': False, 'message_id': '', 'error': err}

        logger.info(
            "Email '%s' sent to %s (message_id=%s)",
            subject,
            clean_email,
            message_id or 'test-backend',
        )
        return {'sent': True, 'message_id': message_id, 'error': ''}
    except Exception as e:
        logger.error("Failed to dispatch email '%s' to %s: %s", subject, clean_email, e)
        return {'sent': False, 'message_id': '', 'error': str(e)}


def _dispatch_email(subject: str, text_content: str, html_content: str, to_email: str) -> bool:
    """Boolean wrapper around send_email_detailed."""
    return send_email_detailed(subject, text_content, html_content, to_email)['sent']


def _render_branded_card(title: str, subtitle: str, body_html: str) -> str:
    """Wraps candidate email content in the SkillCraft.AI dark-navy card layout."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #070B14; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #E2E8F0;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color: #070B14; padding: 40px 15px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" style="max-width: 560px; background-color: #0E1626; border-radius: 16px; border: 1px solid rgba(59, 130, 246, 0.25); box-shadow: 0 20px 40px rgba(0,0,0,0.5); overflow: hidden;">
          <tr>
            <td style="padding: 32px 32px 20px 32px; text-align: center; border-bottom: 1px solid rgba(59, 130, 246, 0.15);">
              <div style="display: inline-block; padding: 10px 14px; background: rgba(59, 130, 246, 0.15); border-radius: 10px; border: 1px solid rgba(59, 130, 246, 0.3); margin-bottom: 12px;">
                <span style="font-size: 20px; font-weight: 800; color: #FFFFFF; letter-spacing: -0.5px;">SkillCraft<span style="color: #3B82F6;">.AI</span></span>
              </div>
              <p style="margin: 0; font-size: 11px; text-transform: uppercase; letter-spacing: 0.15em; color: #60A5FA; font-weight: 700;">{html.escape(subtitle)}</p>
            </td>
          </tr>
          <tr>
            <td style="padding: 32px;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="padding: 20px 32px; background-color: #070B14; text-align: center; font-size: 11px; color: #475569; border-top: 1px solid rgba(255,255,255,0.05);">
              &copy; 2026 SkillCraft.AI Enterprise LMS. All rights reserved.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def send_candidate_welcome_email(
    to_email: str,
    recipient_name: str = None,
    target_role: str = 'AI Software Engineer',
    dashboard_url: str = '',
) -> bool:
    """
    Sends a welcome & onboarding confirmation email when a candidate registers.
    """
    if not dashboard_url:
        base_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8000').rstrip('/')
        dashboard_url = f"{base_url}/accounts/student/dashboard/"
    clean_email = (to_email or '').strip().lower()
    name = (recipient_name or clean_email.split('@')[0] or 'Candidate').strip()
    role = (target_role or 'AI Software Engineer').strip()
    subject = f"Welcome to SkillCraft.AI, {name}! Your Learning Dashboard is Ready"

    body_html = f"""
      <h1 style="margin: 0 0 12px 0; font-size: 22px; font-weight: 700; color: #FFFFFF; text-align: center;">Welcome to SkillCraft.AI</h1>
      <p style="margin: 0 0 18px 0; font-size: 14px; line-height: 1.6; color: #CBD5E1;">
        Hello <strong style="color: #FFFFFF;">{html.escape(name)}</strong>,
      </p>
      <p style="margin: 0 0 18px 0; font-size: 14px; line-height: 1.6; color: #94A3B8;">
        Your candidate account (<strong>{html.escape(clean_email)}</strong>) is now active! You are ready to explore masterclasses, live workshops, AI Mentor coaching, and mock interviews tailored for your career goal:
      </p>
      <div style="background: #070B14; border: 1px solid rgba(59, 130, 246, 0.35); border-radius: 12px; padding: 14px 18px; margin: 20px 0; text-align: center;">
        <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.1em; color: #60A5FA; margin-bottom: 4px;">Target Career Track</div>
        <div style="font-size: 16px; font-weight: 700; color: #FFFFFF;">{html.escape(role)}</div>
      </div>
      <div style="text-align: center; margin: 28px 0 12px 0;">
        <a href="{html.escape(dashboard_url)}" style="display: inline-block; background: linear-gradient(135deg, #2563EB 0%, #6366F1 100%); color: #FFFFFF; text-decoration: none; font-weight: 700; font-size: 14px; padding: 13px 28px; border-radius: 10px;">
          Open Student Dashboard
        </a>
      </div>
      <p style="margin: 24px 0 0 0; font-size: 12px; color: #64748B; text-align: center;">
        Happy learning!<br>The SkillCraft.AI Team
      </p>
    """
    html_content = _render_branded_card(subject, "Candidate Onboarding Confirmed", body_html)
    text_content = (
        f"Hello {name},\n\n"
        f"Welcome to SkillCraft.AI! Your candidate account ({clean_email}) is now active.\n"
        f"Target Career Track: {role}\n\n"
        f"Access your dashboard: {dashboard_url}\n\n"
        "Happy learning!\nThe SkillCraft.AI Team\n"
    )
    return _dispatch_email(subject, text_content, html_content, clean_email)


def send_enrollment_confirmation_email(user, courses, order=None) -> bool:
    """
    Sends course/combo enrollment confirmation email to the enrolled candidate.
    """
    if not user or not getattr(user, 'email', None):
        return False

    course_list = list(courses) if isinstance(courses, (list, tuple, set)) else [courses]
    course_titles = [c.title for c in course_list if c]
    if not course_titles:
        return False

    name = (user.get_full_name() or user.first_name or user.username or 'Candidate').strip()
    subject = f"Enrollment Confirmed: {course_titles[0]}" if len(course_titles) == 1 else f"Enrollment Confirmed: {len(course_titles)} SkillCraft.AI Courses"
    items_html = "".join(
        f"<li style='margin-bottom: 6px; color: #E2E8F0;'>{html.escape(title)}</li>"
        for title in course_titles
    )
    order_line = f"<p style='font-size: 13px; color: #94A3B8;'>Order Reference: <strong style='color: #60A5FA;'>{html.escape(order.order_number)}</strong></p>" if order else ""

    body_html = f"""
      <h1 style="margin: 0 0 12px 0; font-size: 22px; font-weight: 700; color: #FFFFFF; text-align: center;">Enrollment Activated</h1>
      <p style="margin: 0 0 16px 0; font-size: 14px; line-height: 1.6; color: #CBD5E1;">
        Hello <strong style="color: #FFFFFF;">{html.escape(name)}</strong>, your access has been unlocked for:
      </p>
      <ul style="padding-left: 20px; margin: 16px 0; font-size: 14px;">{items_html}</ul>
      {order_line}
      <p style="margin: 20px 0 0 0; font-size: 13px; color: #94A3B8;">
        Log in to your Student Dashboard to start watching your masterclasses and tracking progress.
      </p>
    """
    html_content = _render_branded_card(subject, "Course Enrollment Confirmation", body_html)
    text_content = (
        f"Hello {name},\n\n"
        "Your enrollment is now active for:\n"
        + "\n".join(f" - {t}" for t in course_titles)
        + (f"\n\nOrder Reference: {order.order_number}" if order else "")
        + "\n\nHappy learning!\nThe SkillCraft.AI Team\n"
    )
    return _dispatch_email(subject, text_content, html_content, user.email)


def send_certificate_email(user, course, certificate) -> bool:
    """
    Sends a congratulations email with certificate verification code upon course completion.
    """
    if not user or not getattr(user, 'email', None):
        return False

    name = (user.get_full_name() or user.first_name or user.username or 'Candidate').strip()
    subject = f"Certificate Earned: {course.title} | SkillCraft.AI"
    body_html = f"""
      <h1 style="margin: 0 0 12px 0; font-size: 22px; font-weight: 700; color: #FFFFFF; text-align: center;">Course Completed!</h1>
      <p style="margin: 0 0 16px 0; font-size: 14px; line-height: 1.6; color: #CBD5E1;">
        Congratulations <strong style="color: #FFFFFF;">{html.escape(name)}</strong>! You have completed <strong>{html.escape(course.title)}</strong>.
      </p>
      <div style="background: #070B14; border: 1px solid rgba(16, 185, 129, 0.4); border-radius: 12px; padding: 16px; text-align: center; margin: 20px 0;">
        <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.1em; color: #34D399;">Certificate Code</div>
        <div style="font-size: 20px; font-weight: 800; color: #FFFFFF; font-family: 'Courier New', monospace; margin-top: 4px;">{html.escape(certificate.certificate_code)}</div>
      </div>
      <p style="margin: 16px 0 0 0; font-size: 13px; color: #94A3B8; text-align: center;">
        You can download your PDF certificate anytime from your SkillCraft.AI Certificates portal.
      </p>
    """
    html_content = _render_branded_card(subject, "Official Completion Certificate", body_html)
    text_content = (
        f"Congratulations {name}!\n\n"
        f"You have completed {course.title} on SkillCraft.AI.\n"
        f"Certificate Code: {certificate.certificate_code}\n\n"
        "Download your PDF certificate from the Certificates section of your dashboard.\n"
    )
    return _dispatch_email(subject, text_content, html_content, user.email)


def send_contact_confirmation_email(inquiry) -> bool:
    """Sends an acknowledgment email when a user submits a contact inquiry."""
    if not inquiry or not getattr(inquiry, 'email', None):
        return False

    name = (inquiry.name or 'Learner').strip()
    subject = f"We received your message: {inquiry.subject}"
    body_html = f"""
      <h1 style="margin: 0 0 12px 0; font-size: 20px; font-weight: 700; color: #FFFFFF; text-align: center;">Inquiry Received</h1>
      <p style="margin: 0 0 14px 0; font-size: 14px; line-height: 1.6; color: #CBD5E1;">
        Hello <strong style="color: #FFFFFF;">{html.escape(name)}</strong>, thank you for contacting SkillCraft.AI.
      </p>
      <p style="margin: 0 0 14px 0; font-size: 14px; line-height: 1.6; color: #94A3B8;">
        Our academic counseling team has received your inquiry regarding <strong>{html.escape(inquiry.subject)}</strong> and will reply shortly.
      </p>
    """
    html_content = _render_branded_card(subject, "Academic Support Confirmation", body_html)
    text_content = (
        f"Hello {name},\n\n"
        f"Thank you for reaching out to SkillCraft.AI regarding '{inquiry.subject}'. "
        "Our academic counseling team will get back to you shortly.\n"
    )
    return _dispatch_email(subject, text_content, html_content, inquiry.email)


def send_live_class_notification(user, live_class, action: str = 'scheduled') -> bool:
    """Notifies an enrolled student when a live class is scheduled or updated."""
    if not user or not getattr(user, 'email', None):
        return False

    name = (user.get_full_name() or user.first_name or user.username or 'Student').strip()
    start_str = live_class.scheduled_start_time.strftime('%d %b %Y, %I:%M %p')
    subject = f"Live Class {action.title()}: {live_class.title} | {live_class.course.title}"
    body_html = f"""
      <h1 style="margin: 0 0 12px 0; font-size: 20px; font-weight: 700; color: #FFFFFF; text-align: center;">Live Class {html.escape(action.title())}</h1>
      <p style="margin: 0 0 14px 0; font-size: 14px; color: #CBD5E1;">
        Hello <strong>{html.escape(name)}</strong>, a live session for <strong>{html.escape(live_class.course.title)}</strong> has been {html.escape(action)}.
      </p>
      <div style="background: #070B14; border: 1px solid rgba(59, 130, 246, 0.3); border-radius: 10px; padding: 14px; font-size: 13px; color: #CBD5E1;">
        <div><strong>Topic:</strong> {html.escape(live_class.title)}</div>
        <div><strong>Date &amp; Time:</strong> {html.escape(start_str)} ({live_class.duration_minutes} mins)</div>
      </div>
      <div style="text-align:center; margin-top:20px;">
        <a href="{html.escape(live_class.meeting_link)}" style="display:inline-block;background:#2563EB;color:#fff;padding:11px 22px;border-radius:8px;text-decoration:none;font-weight:700;">Join Live Session</a>
      </div>
    """
    html_content = _render_branded_card(subject, "Live Masterclass Notification", body_html)
    text_content = (
        f"Hello {name},\n\n"
        f"Live Class {action}: {live_class.title} ({live_class.course.title})\n"
        f"Scheduled: {start_str} ({live_class.duration_minutes} mins)\n"
        f"Meeting Link: {live_class.meeting_link}\n"
    )
    return _dispatch_email(subject, text_content, html_content, user.email)


def send_otp_email_detailed(to_email: str, otp_code: str, recipient_name: str = None) -> dict:
    """
    Dispatches a branded 6-digit OTP verification email via Gmail API.
    Does not swallow exceptions or log the OTP code in plain logs; returns
    {'sent': bool, 'message_id': str, 'error': str}.
    """
    clean_email = (to_email or '').strip().lower()
    name = (recipient_name or 'Candidate').strip()
    subject = "Your SkillCraft.AI Verification Code"

    body_html = f"""
      <h1 style="margin: 0 0 12px 0; font-size: 22px; font-weight: 700; color: #FFFFFF; text-align: center;">Verify Your Email Address</h1>
      <p style="margin: 0 0 24px 0; font-size: 14px; line-height: 1.6; color: #94A3B8; text-align: center;">
        Hello <strong style="color: #F8FAFC;">{html.escape(name)}</strong>, use the 6-digit verification code below to complete your SkillCraft.AI verification.
      </p>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin: 24px 0;">
        <tr>
          <td align="center">
            <div style="background: #070B14; border: 2px solid #3B82F6; border-radius: 12px; padding: 18px 24px; display: inline-block; text-align: center;">
              <div style="font-size: 36px; font-weight: 800; letter-spacing: 0.35em; color: #60A5FA; font-family: 'Courier New', Courier, monospace; margin-left: 0.35em;">
                {html.escape(str(otp_code))}
              </div>
            </div>
          </td>
        </tr>
      </table>
      <p style="margin: 16px 0 0 0; font-size: 13px; color: #94A3B8; text-align: center;">
        This code is valid for <strong>10 minutes</strong>. Never share this code with anyone.
      </p>
    """
    html_content = _render_branded_card(subject, "Enterprise LMS & Talent Acceleration", body_html)
    text_content = (
        f"SkillCraft.AI - Email Verification\n"
        f"==================================\n\n"
        f"Hello {name},\n\n"
        f"Your 6-digit verification code is: {otp_code}\n\n"
        f"This code is valid for 10 minutes. Never share it with anyone.\n\n"
        f"SkillCraft.AI Enterprise LMS Team\n"
    )
    logger.info("Dispatching OTP email to %s", clean_email)
    return send_email_detailed(subject, text_content, html_content, clean_email)


def send_otp_email(to_email: str, otp_code: str, recipient_name: str = None) -> bool:
    """Boolean wrapper for OTP email delivery; returns True only on confirmed send."""
    return send_otp_email_detailed(to_email, otp_code, recipient_name)['sent']


def issue_and_send_otp(email: str, user=None, recipient_name: str = None) -> dict:
    """
    Generates a 6-digit EmailOTPVerification record (10-minute expiry) and sends it via Gmail API.
    If Gmail API delivery fails, marks the newly created OTP unused=False (invalidated)
    and returns sent=False so failed deliveries are never reported as sent.
    """
    from .models import EmailOTPVerification

    clean_email = (email or '').strip().lower()
    if not clean_email or '@' not in clean_email:
        return {'sent': False, 'message_id': '', 'error': 'A valid email address is required.', 'otp': None}

    otp_record = EmailOTPVerification.generate_otp(clean_email, user=user)
    name = recipient_name or (user.get_full_name() or user.first_name if user else None) or clean_email.split('@')[0]
    result = send_otp_email_detailed(clean_email, otp_record.otp_code, recipient_name=name)

    if not result['sent']:
        otp_record.is_used = True
        otp_record.save(update_fields=['is_used'])
        return {'sent': False, 'message_id': '', 'error': result['error'], 'otp': None}

    return {'sent': True, 'message_id': result['message_id'], 'error': '', 'otp': otp_record}


def verify_email_otp(email: str, otp_code: str) -> dict:
    """
    Validates a submitted 6-digit OTP against the latest unused EmailOTPVerification record,
    enforcing 10-minute expiry and 5-attempt lockout.
    """
    from .models import EmailOTPVerification

    clean_email = (email or '').strip().lower()
    clean_code = (otp_code or '').strip()
    if not clean_email or not clean_code:
        return {'verified': False, 'error': 'Email and OTP code are required.'}

    otp_record = EmailOTPVerification.objects.filter(
        email__iexact=clean_email,
        is_used=False,
    ).order_by('-created_at').first()

    if not otp_record:
        return {'verified': False, 'error': 'No active OTP found. Please request a new code.'}

    if timezone.now() > otp_record.expires_at:
        otp_record.is_used = True
        otp_record.save(update_fields=['is_used'])
        return {'verified': False, 'error': 'OTP has expired. Please request a new code.'}

    if otp_record.attempts >= 5:
        otp_record.is_used = True
        otp_record.save(update_fields=['is_used'])
        return {'verified': False, 'error': 'Too many invalid attempts. Please request a new code.'}

    if otp_record.otp_code != clean_code:
        otp_record.attempts += 1
        if otp_record.attempts >= 5:
            otp_record.is_used = True
        otp_record.save(update_fields=['attempts', 'is_used'])
        return {'verified': False, 'error': 'Invalid OTP code.'}

    otp_record.is_used = True
    otp_record.save(update_fields=['is_used'])
    return {'verified': True, 'error': '', 'otp': otp_record}


def send_payment_receipt_email(user, order, payment, courses) -> dict:
    """
    Sends an itemized Razorpay payment receipt email to the student's email via Gmail API.
    Returns {'sent': bool, 'message_id': str, 'error': str}.
    """
    if not user or not getattr(user, 'email', None):
        return {'sent': False, 'message_id': '', 'error': 'Student email address is missing.'}

    clean_email = user.email.strip().lower()
    name = (user.get_full_name() or user.first_name or user.username or 'Candidate').strip()
    course_list = list(courses) if isinstance(courses, (list, tuple, set)) else [courses]
    course_titles = [c.title for c in course_list if c]
    if not course_titles and order.course:
        course_titles = [order.course.title]
    elif not course_titles and order.combo_package:
        course_titles = [order.combo_package.title]

    subject = f"Payment Receipt #{order.order_number} | SkillCraft.AI"
    items_html = "".join(
        f"<li style='margin-bottom: 6px; color: #E2E8F0;'>{html.escape(t)}</li>"
        for t in course_titles
    ) or "<li style='color: #E2E8F0;'>SkillCraft.AI Course Enrollment</li>"

    paid_at = payment.created_at.strftime('%d %b %Y, %I:%M %p %Z') if payment.created_at else timezone.now().strftime('%d %b %Y')
    body_html = f"""
      <h1 style="margin: 0 0 12px 0; font-size: 22px; font-weight: 700; color: #FFFFFF; text-align: center;">Payment Receipt</h1>
      <p style="margin: 0 0 18px 0; font-size: 14px; line-height: 1.6; color: #CBD5E1;">
        Hello <strong style="color: #FFFFFF;">{html.escape(name)}</strong>, thank you for your payment! Your Razorpay transaction has been verified and your enrollment is active.
      </p>
      <div style="background: #070B14; border: 1px solid rgba(59, 130, 246, 0.3); border-radius: 12px; padding: 16px 20px; margin: 18px 0;">
        <table width="100%" cellspacing="0" cellpadding="6" style="font-size: 13px; color: #CBD5E1;">
          <tr><td style="color:#94A3B8;">Receipt / Order No:</td><td align="right"><strong style="color:#60A5FA;">{html.escape(order.order_number)}</strong></td></tr>
          <tr><td style="color:#94A3B8;">Razorpay Payment ID:</td><td align="right"><strong>{html.escape(payment.razorpay_payment_id or 'Verified')}</strong></td></tr>
          <tr><td style="color:#94A3B8;">Razorpay Order ID:</td><td align="right">{html.escape(order.razorpay_order_id or 'N/A')}</td></tr>
          <tr><td style="color:#94A3B8;">Amount Paid:</td><td align="right"><strong style="color:#34D399;">{html.escape(payment.currency)} {payment.amount}</strong></td></tr>
          <tr><td style="color:#94A3B8;">Status:</td><td align="right"><strong style="color:#34D399;">PAID &amp; VERIFIED</strong></td></tr>
          <tr><td style="color:#94A3B8;">Date:</td><td align="right">{html.escape(paid_at)}</td></tr>
        </table>
      </div>
      <p style="margin: 14px 0 8px 0; font-size: 13px; font-weight: 600; color: #FFFFFF;">Unlocked Course Access:</p>
      <ul style="padding-left: 20px; margin: 0 0 18px 0; font-size: 13px;">{items_html}</ul>
    """
    html_content = _render_branded_card(subject, "Verified Razorpay Payment Receipt", body_html)
    text_content = (
        f"SkillCraft.AI - Verified Payment Receipt\n"
        f"========================================\n\n"
        f"Hello {name},\n\n"
        f"Your Razorpay payment has been verified.\n"
        f"Order Number: {order.order_number}\n"
        f"Razorpay Payment ID: {payment.razorpay_payment_id or 'Verified'}\n"
        f"Amount Paid: {payment.currency} {payment.amount}\n"
        f"Status: PAID & VERIFIED\n\n"
        f"Courses Unlocked:\n"
        + "\n".join(f" - {t}" for t in course_titles)
        + "\n\nHappy learning!\nThe SkillCraft.AI Team\n"
    )
    return send_email_detailed(subject, text_content, html_content, clean_email)
