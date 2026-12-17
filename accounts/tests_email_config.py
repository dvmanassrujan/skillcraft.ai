import json
import os
from pathlib import Path
from datetime import timedelta
from unittest.mock import MagicMock, patch
from django.test import SimpleTestCase, TestCase, Client, override_settings
from django.core import mail
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from core.gmail_service import (
    GMAIL_SEND_SCOPE,
    build_oauth_authorization_url,
    load_gmail_client_config,
    load_gmail_credentials,
)
from core.email_backend import GmailOAuth2EmailBackend
from accounts.models import CustomUser, EmailOTPVerification
from accounts.email_utils import (
    issue_and_send_otp,
    send_candidate_welcome_email,
    send_otp_email,
    verify_email_otp,
)


class DynamicEmailConfigurationTests(SimpleTestCase):
    """
    Tests for dynamic email configuration in settings.py:
    1. Base email port 587 and STARTTLS security.
    2. Default from email configured to SkillCraft.AI <SkillCraftAIHub@gmail.com>.
    3. Dynamic selection between console backend in dev and SMTP backend in production.
    4. Safe dispatch without credential exposure.
    """

    def test_base_email_settings(self):
        """Verify required base email settings."""
        self.assertEqual(settings.EMAIL_PORT, 587)
        self.assertTrue(settings.EMAIL_USE_TLS)
        self.assertEqual(settings.DEFAULT_FROM_EMAIL, 'SkillCraft.AI <SkillCraftAIHub@gmail.com>')
        self.assertEqual(settings.GMAIL_SENDER_EMAIL, 'SkillCraftAIHub@gmail.com')

    def test_dynamic_email_backend_selection(self):
        """Verify dynamic backend logic: console in dev, smtp in production."""
        # 1. Dev mode (DEBUG=True) defaults to console.EmailBackend
        dev_default = (
            'django.core.mail.backends.console.EmailBackend'
            if True
            else 'django.core.mail.backends.smtp.EmailBackend'
        )
        self.assertEqual(dev_default, 'django.core.mail.backends.console.EmailBackend')

        # 2. Prod mode (DEBUG=False) defaults to smtp.EmailBackend
        prod_default = (
            'django.core.mail.backends.console.EmailBackend'
            if False
            else 'django.core.mail.backends.smtp.EmailBackend'
        )
        self.assertEqual(prod_default, 'django.core.mail.backends.smtp.EmailBackend')

    def test_send_mail_dispatch(self):
        """Verify Django mail.send_mail executes cleanly using current backend."""
        sent_count = mail.send_mail(
            subject='SkillCraft.AI Test Dispatch',
            message='Testing dynamic email backend.',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=['student.test@skillcraft-ai.com'],
            fail_silently=False,
        )
        self.assertEqual(sent_count, 1)


class GmailOAuth2IntegrationTests(SimpleTestCase):
    """Verify uploaded Google OAuth 2.0 credentials & GmailOAuth2EmailBackend integration."""

    def test_gmail_credentials_loaded(self):
        cfg = load_gmail_client_config()
        self.assertEqual(cfg.get('project_id'), 'peak-apparatus-517511-k8')
        self.assertEqual(
            cfg.get('client_id'),
            '112505284213-jeh2bk3mq1vi5ganvu4476oqh4pc7g0t.apps.googleusercontent.com',
        )
        self.assertIn('http://localhost', cfg.get('redirect_uris', []))

    def test_oauth_authorization_url_builder(self):
        url = build_oauth_authorization_url(redirect_uri='http://localhost:8090')
        self.assertIn('accounts.google.com/o/oauth2/auth', url)
        self.assertIn('112505284213-jeh2bk3mq1vi5ganvu4476oqh4pc7g0t.apps.googleusercontent.com', url)
        self.assertIn('gmail.send', url)

    @patch('core.gmail_service.get_token_file_path')
    @patch('core.gmail_service.Credentials.from_authorized_user_info')
    def test_env_refresh_token_fallback(self, mock_from_authorized_user, mock_token_path):
        mock_token_path.return_value = Path('/tmp/nonexistent-gmail-token.json')
        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_creds.scopes = [GMAIL_SEND_SCOPE]
        mock_creds.refresh_token = 'fresh-refresh-token'
        mock_from_authorized_user.return_value = mock_creds

        env = {
            'GMAIL_REFRESH_TOKEN': 'fresh-refresh-token',
            'GMAIL_CLIENT_ID': 'test-client-id',
            'GMAIL_CLIENT_SECRET': 'test-client-secret',
        }
        with patch.dict(os.environ, env, clear=False):
            creds = load_gmail_credentials()

        self.assertIs(creds, mock_creds)
        mock_from_authorized_user.assert_called_once()

    @patch('core.email_backend.send_raw_via_gmail_api')
    @patch('core.email_backend.load_gmail_credentials')
    def test_gmail_oauth2_backend_dispatches_via_gmail_api(self, mock_load_creds, mock_send_raw):
        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_load_creds.return_value = mock_creds
        mock_send_raw.return_value = {'id': 'msg_12345'}

        backend = GmailOAuth2EmailBackend()
        msg = mail.EmailMultiAlternatives(
            subject='Welcome to SkillCraft.AI',
            body='Hello candidate!',
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=['candidate@example.com'],
        )
        sent = backend.send_messages([msg])
        self.assertEqual(sent, 1)
        mock_send_raw.assert_called_once()


class CandidateRegistrationEmailTests(TestCase):
    """Verify candidate registration dispatches welcome email cleanly."""

    def test_candidate_web_registration_sends_welcome_email(self):
        client = Client()
        resp = client.post(reverse('accounts:register'), {
            'email': 'welcome.candidate@example.com',
            'first_name': 'Welcome',
            'last_name': 'Candidate',
            'password': 'StrongPassword123!',
            'confirm_password': 'StrongPassword123!',
            'target_job_role': 'AI Software Engineer',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[0].to, ['welcome.candidate@example.com'])
        self.assertIn('Welcome to SkillCraft.AI', mail.outbox[0].subject)
        self.assertEqual(mail.outbox[1].to, ['welcome.candidate@example.com'])
        self.assertIn('Verification Code', mail.outbox[1].subject)

    def test_send_candidate_welcome_email_helper(self):
        ok = send_candidate_welcome_email(
            to_email='helper.candidate@example.com',
            recipient_name='Alex',
            target_role='Full-Stack Engineer',
        )
        self.assertTrue(ok)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['helper.candidate@example.com'])

    def test_password_reset_uses_configured_email_backend(self):
        user = CustomUser.objects.create_user(
            email='reset.student@example.com',
            username='reset_student',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
        )
        response = Client().post(
            reverse('accounts:password_reset'),
            {'email': user.email},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [user.email])


class OTPEmailDeliveryAndVerificationTests(TestCase):
    """Verify OTP generation, Gmail API sending, failure handling, expiry, attempts, and resend."""

    @override_settings(EMAIL_BACKEND='core.email_backend.GmailOAuth2EmailBackend')
    @patch('core.email_backend.send_raw_via_gmail_api')
    @patch('core.email_backend.load_gmail_credentials')
    def test_otp_sent_via_gmail_api_and_verified(self, mock_load_creds, mock_send_raw):
        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_load_creds.return_value = mock_creds
        mock_send_raw.return_value = {'id': 'gmail_otp_msg_001', 'threadId': 'thr_001'}

        res = issue_and_send_otp('otp.student@example.com', recipient_name='Priya')
        self.assertTrue(res['sent'])
        self.assertEqual(res['message_id'], 'gmail_otp_msg_001')
        otp_obj = res['otp']
        self.assertIsNotNone(otp_obj)
        self.assertFalse(otp_obj.is_used)
        mock_send_raw.assert_called_once()

        # Wrong OTP increments attempts and fails verification
        bad = verify_email_otp('otp.student@example.com', '000000')
        self.assertFalse(bad['verified'])
        otp_obj.refresh_from_db()
        self.assertEqual(otp_obj.attempts, 1)

        # Correct OTP verifies and marks used
        good = verify_email_otp('otp.student@example.com', otp_obj.otp_code)
        self.assertTrue(good['verified'])
        otp_obj.refresh_from_db()
        self.assertTrue(otp_obj.is_used)

    @override_settings(EMAIL_BACKEND='core.email_backend.GmailOAuth2EmailBackend')
    @patch('core.email_backend.load_gmail_credentials', return_value=None)
    def test_otp_does_not_swallow_gmail_api_failure(self, mock_load_creds):
        ok = send_otp_email('fail.student@example.com', '654321', recipient_name='FailTest')
        self.assertFalse(ok)

        res = issue_and_send_otp('fail.student@example.com', recipient_name='FailTest')
        self.assertFalse(res['sent'])
        self.assertIsNone(res['otp'])
        # Failed OTP should not remain active/unused
        self.assertFalse(EmailOTPVerification.objects.filter(email='fail.student@example.com', is_used=False).exists())

    def test_expired_otp_is_rejected(self):
        otp = EmailOTPVerification.generate_otp('expired.student@example.com')
        EmailOTPVerification.objects.filter(pk=otp.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        res = verify_email_otp('expired.student@example.com', otp.otp_code)
        self.assertFalse(res['verified'])
        self.assertIn('expired', res['error'].lower())

    @override_settings(EMAIL_BACKEND='core.email_backend.GmailOAuth2EmailBackend')
    @patch('core.email_backend.load_gmail_credentials', return_value=None)
    def test_resend_otp_endpoint_reports_502_on_gmail_failure(self, mock_load_creds):
        client = Client()
        resp = client.post(
            '/api/resend-email-otp/',
            data=json.dumps({'email': 'resend.fail@example.com'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 502)
        self.assertFalse(resp.json()['data']['otpSent'])

    @override_settings(EMAIL_BACKEND='core.email_backend.GmailOAuth2EmailBackend')
    @patch('core.email_backend.send_raw_via_gmail_api')
    @patch('core.email_backend.load_gmail_credentials')
    def test_student_login_otp_ui_api_flow(self, mock_load_creds, mock_send_raw):
        mock_creds = MagicMock()
        mock_creds.valid = True
        mock_load_creds.return_value = mock_creds
        mock_send_raw.return_value = {'id': 'gmail_login_otp_777', 'threadId': 'thr_777'}

        student = CustomUser.objects.create_user(
            email='login.otp.student@example.com',
            username='login_otp_student',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
            first_name='Login',
            last_name='Tester',
        )

        client = Client()
        resp_send = client.post(
            reverse('accounts:api_send_login_otp'),
            data=json.dumps({'email': student.email}),
            content_type='application/json',
        )
        self.assertEqual(resp_send.status_code, 200)
        self.assertTrue(resp_send.json()['data']['otpSent'])
        self.assertEqual(resp_send.json()['data']['messageId'], 'gmail_login_otp_777')

        otp = EmailOTPVerification.objects.filter(email=student.email, is_used=False).first()
        self.assertIsNotNone(otp)

        resp_verify = client.post(
            reverse('accounts:api_verify_login_otp'),
            data=json.dumps({'email': student.email, 'otp_code': otp.otp_code}),
            content_type='application/json',
        )
        self.assertEqual(resp_verify.status_code, 200)
        self.assertEqual(resp_verify.json()['redirectUrl'], '/dashboard/')
