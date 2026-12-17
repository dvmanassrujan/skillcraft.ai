import hashlib
import hmac
import json
import time
from unittest.mock import Mock, patch

from django.test import Client, TestCase, override_settings
from django.utils import timezone

from urllib.parse import parse_qs, urlparse
from accounts.models import CustomUser
from courses.models import CourseCategory, Course
from interviews.models import JobOpportunity
from payments.models import Order, Payment
from .click_to_chat import (
    ClickToChatConfigurationError,
    generate_admission_enquiry_link,
    generate_course_enquiry_link,
    generate_general_enquiry_link,
    generate_payment_support_link,
    generate_technical_support_link,
    generate_whatsapp_link,
    get_click_to_chat_status,
    get_whatsapp_base_url,
    get_whatsapp_number,
)
from .client import WhatsAppCloudClient, WhatsAppConfigurationError, is_cloud_api_enabled
from .models import (
    WhatsAppDeliveryLog,
    WhatsAppMessage,
    WhatsAppPhoneVerification,
    WhatsAppTemplate,
    WhatsAppWebhookEvent,
)
from .services import (
    send_job_notification,
    send_payment_confirmation,
    send_template_message,
    send_otp,
    verify_otp,
)


WHATSAPP_SETTINGS = {
    "WHATSAPP_ENABLED": True,
    "WHATSAPP_INTEGRATION_TYPE": "cloud_api",
    "WHATSAPP_CLOUD_API_ENABLED": True,
    "WHATSAPP_ACCESS_TOKEN": "test-access-token",
    "WHATSAPP_PHONE_NUMBER_ID": "123456789",
    "WHATSAPP_BUSINESS_ACCOUNT_ID": "987654321",
    "WHATSAPP_API_VERSION": "vXX.X",
    "WHATSAPP_VERIFY_TOKEN": "test-verify-token",
    "WHATSAPP_APP_SECRET": "test-app-secret",
    "WHATSAPP_OTP_TEMPLATE": "skillcraft_otp",
    "WHATSAPP_PAYMENT_TEMPLATE": "skillcraft_payment",
    "WHATSAPP_JOB_TEMPLATE": "skillcraft_job",
    "WHATSAPP_DEFAULT_COUNTRY_CODE": "91",
    "WHATSAPP_DEFAULT_LANGUAGE": "en",
    "WHATSAPP_API_TIMEOUT": 30,
}


def meta_response(message_id="wamid.test"):
    response = Mock()
    response.ok = True
    response.status_code = 200
    response.json.return_value = {"messages": [{"id": message_id}]}
    return response


def signature_for(body):
    digest = hmac.new(
        WHATSAPP_SETTINGS["WHATSAPP_APP_SECRET"].encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


@override_settings(**WHATSAPP_SETTINGS)
class WhatsAppClientTests(TestCase):
    @patch("whatsapp_integration.client.requests.request")
    def test_template_send_uses_official_graph_endpoint(self, mock_request):
        mock_request.return_value = meta_response()
        client = WhatsAppCloudClient()
        response = client.send_template("917847973888", "skillcraft_otp", ["123456"])

        self.assertEqual(response["messages"][0]["id"], "wamid.test")
        request_args = mock_request.call_args
        self.assertIn("graph.facebook.com/vXX.X/123456789/messages", request_args.kwargs["url"])
        self.assertEqual(
            request_args.kwargs["headers"]["Authorization"],
            "Bearer test-access-token",
        )
        self.assertEqual(
            request_args.kwargs["json"]["template"]["components"][0]["parameters"][0]["text"],
            "123456",
        )

    def test_missing_credentials_are_rejected(self):
        with override_settings(WHATSAPP_ACCESS_TOKEN="", WHATSAPP_PHONE_NUMBER_ID=""):
            with self.assertRaises(WhatsAppConfigurationError):
                WhatsAppCloudClient().validate_configuration()

    @override_settings(WHATSAPP_ENABLED=False)
    def test_disabled_integration_does_not_call_meta(self):
        result = send_template_message(
            recipient="917847973888",
            template_name="skillcraft_otp",
            parameters=["123456"],
        )
        self.assertFalse(result["sent"])
        self.assertEqual(result["error"], "WhatsApp integration is disabled.")


@override_settings(**WHATSAPP_SETTINGS)
class WhatsAppOTPTests(TestCase):
    def setUp(self):
        WhatsAppTemplate.objects.update(
            approval_status=WhatsAppTemplate.ApprovalStatus.APPROVED
        )
        self.user = CustomUser.objects.create_user(
            email="otp.student@example.com",
            username="otp_student",
            password="TestPass123!",
            phone_number="917847973888",
        )

    @patch("whatsapp_integration.client.requests.request")
    def test_otp_is_hashed_and_verified_once(self, mock_request):
        mock_request.return_value = meta_response("wamid.otp")
        result = send_otp(user=self.user, phone_number="7847973888")
        self.assertTrue(result["sent"])

        verification = result["verification"]
        otp = mock_request.call_args.kwargs["json"]["template"]["components"][0]["parameters"][0]["text"]
        self.assertNotEqual(verification.otp_hash, otp)
        self.assertTrue(verification.check_otp(otp))

        verified = verify_otp(phone_number="7847973888", otp=otp, user=self.user)
        self.assertTrue(verified["verified"])
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.phone_verified_at)
        self.assertEqual(self.user.phone_number, "917847973888")

        reuse = verify_otp(phone_number="7847973888", otp=otp, user=self.user)
        self.assertFalse(reuse["verified"])

    @patch("whatsapp_integration.client.requests.request")
    def test_otp_expiry_and_attempt_limit(self, mock_request):
        mock_request.return_value = meta_response("wamid.expiry")
        result = send_otp(user=self.user, phone_number="7847973888")
        verification = result["verification"]
        verification.expires_at = timezone.now() - timezone.timedelta(minutes=1)
        verification.save(update_fields=["expires_at"])

        expired = verify_otp(phone_number="7847973888", otp="123456", user=self.user)
        self.assertFalse(expired["verified"])
        verification.refresh_from_db()
        self.assertTrue(verification.is_used)

        mock_request.reset_mock()
        result = send_otp(user=self.user, phone_number="7847973888")
        verification = result["verification"]
        for _ in range(5):
            invalid = verify_otp(phone_number="7847973888", otp="000000", user=self.user)
        self.assertFalse(invalid["verified"])
        verification.refresh_from_db()
        self.assertTrue(verification.is_used)

    @patch("whatsapp_integration.client.requests.request")
    def test_resend_cooldown_is_enforced(self, mock_request):
        mock_request.return_value = meta_response("wamid.cooldown")
        first = send_otp(user=self.user, phone_number="7847973888")
        second = send_otp(user=self.user, phone_number="7847973888")

        self.assertTrue(first["sent"])
        self.assertFalse(second["sent"])
        self.assertGreater(second["retry_after"], 0)
        self.assertEqual(mock_request.call_count, 1)


@override_settings(**WHATSAPP_SETTINGS)
class WhatsAppWorkflowTests(TestCase):
    def setUp(self):
        WhatsAppTemplate.objects.update(
            approval_status=WhatsAppTemplate.ApprovalStatus.APPROVED
        )
        self.user = CustomUser.objects.create_user(
            email="workflow.student@example.com",
            username="workflow_student",
            password="TestPass123!",
            phone_number="917847973888",
            whatsapp_number="917847973888",
        )

    @patch("whatsapp_integration.client.requests.request")
    def test_payment_notification_is_idempotent(self, mock_request):
        mock_request.return_value = meta_response("wamid.payment")
        order = Order.objects.create(
            order_number="ORDER-WA-001",
            user=self.user,
            item_type=Order.ItemType.COURSE,
            total_amount="499.00",
            status=Order.Status.COMPLETED,
        )
        payment = Payment.objects.create(
            order=order,
            user=self.user,
            amount="499.00",
            razorpay_payment_id="pay_wa_001",
            status=Payment.Status.SUCCESS,
        )

        first = send_payment_confirmation(order, payment)
        second = send_payment_confirmation(order, payment)

        self.assertTrue(first["sent"])
        self.assertTrue(second["sent"])
        self.assertEqual(mock_request.call_count, 1)

    @patch("whatsapp_integration.client.requests.request")
    def test_candidate_signup_whatsapp_otp_flow(self, mock_request):
        mock_request.return_value = meta_response("wamid.signup")
        signup = self.client.post(
            "/api/candidate-signup/",
            data=json.dumps(
                {
                    "email": "signup.otp@example.com",
                    "password": "TestPass123!",
                    "confirm_password": "TestPass123!",
                    "first_name": "OTP",
                    "last_name": "Student",
                    "phone_number": "7847973888",
                    "target_job_role": "Django Developer",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(signup.status_code, 201)
        self.assertTrue(signup.json()["data"]["phoneOtpSent"])

        otp = mock_request.call_args.kwargs["json"]["template"]["components"][0]["parameters"][0]["text"]
        verify = self.client.post(
            "/api/whatsapp/verify-otp/",
            data=json.dumps(
                {
                    "email": "signup.otp@example.com",
                    "phone_number": "7847973888",
                    "otp": otp,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(verify.status_code, 200)
        user = CustomUser.objects.get(email="signup.otp@example.com")
        self.assertIsNotNone(user.phone_verified_at)

    @patch("whatsapp_integration.client.requests.request")
    def test_job_notification_respects_opt_out(self, mock_request):
        self.user.whatsapp_opt_in = False
        self.user.save(update_fields=["whatsapp_opt_in"])
        job = JobOpportunity.objects.create(
            title="Django Developer",
            company_name="Example Co",
            location="Bengaluru",
            description="Django role",
            apply_url="https://example.com/jobs/1",
        )
        result = send_job_notification(self.user, job)
        self.assertFalse(result["sent"])
        mock_request.assert_not_called()

    @patch("whatsapp_integration.client.requests.request")
    def test_job_notification_is_sent_for_opted_in_student(self, mock_request):
        mock_request.return_value = meta_response("wamid.job")
        job = JobOpportunity.objects.create(
            title="Django Developer",
            company_name="Example Co",
            location="Bengaluru",
            description="Django role",
            apply_url="https://example.com/jobs/1",
        )
        result = send_job_notification(self.user, job)
        self.assertTrue(result["sent"])
        self.assertEqual(mock_request.call_count, 1)

    @patch("whatsapp_integration.client.requests.request")
    def test_rejected_template_is_not_sent(self, mock_request):
        WhatsAppTemplate.objects.filter(name="skillcraft_otp").update(
            approval_status=WhatsAppTemplate.ApprovalStatus.REJECTED
        )
        result = send_template_message(
            recipient="917847973888",
            template_name="skillcraft_otp",
            parameters=["123456"],
        )
        self.assertFalse(result["sent"])
        mock_request.assert_not_called()

    @patch("whatsapp_integration.client.requests.request")
    def test_meta_api_error_is_recorded_without_retry(self, mock_request):
        response = Mock()
        response.ok = False
        response.status_code = 401
        response.json.return_value = {
            "error": {"code": 190, "message": "Invalid OAuth access token."}
        }
        mock_request.return_value = response
        result = send_template_message(
            recipient="917847973888",
            template_name="skillcraft_otp",
            parameters=["123456"],
        )
        self.assertFalse(result["sent"])
        self.assertEqual(mock_request.call_count, 1)
        message = WhatsAppMessage.objects.get(idempotency_key=None)
        self.assertEqual(message.status, WhatsAppMessage.Status.FAILED)


@override_settings(**WHATSAPP_SETTINGS)
class WhatsAppWebhookTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_webhook_get_verification(self):
        response = self.client.get(
            "/webhooks/whatsapp/",
            {
                "hub.mode": "subscribe",
                "hub.verify_token": "test-verify-token",
                "hub.challenge": "challenge-token",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.decode(), "challenge-token")

    def test_webhook_signature_validation(self):
        body = json.dumps({"entry": []}).encode("utf-8")
        bad = self.client.post(
            "/webhooks/whatsapp/",
            data=body,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256="sha256=bad",
        )
        self.assertEqual(bad.status_code, 403)

        valid = self.client.post(
            "/webhooks/whatsapp/",
            data=body,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=signature_for(body),
        )
        self.assertEqual(valid.status_code, 200)

    def test_delivery_status_updates_message(self):
        message = WhatsAppMessage.objects.create(
            recipient_phone="917847973888",
            meta_message_id="wamid.status",
            status=WhatsAppMessage.Status.ACCEPTED,
        )
        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "statuses": [
                                    {
                                        "id": "wamid.status",
                                        "status": "delivered",
                                        "timestamp": str(int(time.time())),
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body = json.dumps(payload).encode("utf-8")
        response = self.client.post(
            "/webhooks/whatsapp/",
            data=body,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=signature_for(body),
        )
        self.assertEqual(response.status_code, 200)
        message.refresh_from_db()
        self.assertEqual(message.status, WhatsAppMessage.Status.DELIVERED)
        self.assertTrue(WhatsAppDeliveryLog.objects.filter(message=message).exists())
        self.assertTrue(WhatsAppWebhookEvent.objects.filter(processed=True).exists())

    def test_duplicate_status_event_is_processed_once(self):
        message = WhatsAppMessage.objects.create(
            recipient_phone="917847973888",
            meta_message_id="wamid.duplicate",
            status=WhatsAppMessage.Status.ACCEPTED,
        )
        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "statuses": [
                                    {
                                        "id": "wamid.duplicate",
                                        "status": "read",
                                        "timestamp": str(int(time.time())),
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body = json.dumps(payload).encode("utf-8")
        for _ in range(2):
            response = self.client.post(
                "/webhooks/whatsapp/",
                data=body,
                content_type="application/json",
                HTTP_X_HUB_SIGNATURE_256=signature_for(body),
            )
            self.assertEqual(response.status_code, 200)

        message.refresh_from_db()
        self.assertEqual(message.status, WhatsAppMessage.Status.READ)
        self.assertEqual(
            WhatsAppWebhookEvent.objects.filter(event_type="message_status").count(),
            1,
        )
        self.assertEqual(WhatsAppDeliveryLog.objects.filter(message=message).count(), 1)

    def test_incoming_stop_message_opts_out_student(self):
        user = CustomUser.objects.create_user(
            email="optout.student@example.com",
            username="optout_student",
            password="TestPass123!",
            phone_number="917847973888",
            whatsapp_number="917847973888",
        )
        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "id": "wamid.incoming",
                                        "from": "917847973888",
                                        "type": "text",
                                        "text": {"body": "STOP"},
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body = json.dumps(payload).encode("utf-8")
        response = self.client.post(
            "/webhooks/whatsapp/",
            data=body,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=signature_for(body),
        )
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertFalse(user.whatsapp_opt_in)


CLICK_TO_CHAT_SETTINGS = {
    "WHATSAPP_ENABLED": True,
    "WHATSAPP_INTEGRATION_TYPE": "click_to_chat",
    "WHATSAPP_PHONE_NUMBER": "919876543210",
    "WHATSAPP_DEFAULT_COUNTRY_CODE": "91",
    "WHATSAPP_BASE_URL": "https://wa.me",
    "WHATSAPP_DEFAULT_LANGUAGE": "en",
    "WHATSAPP_CLOUD_API_ENABLED": False,
    "WHATSAPP_ACCESS_TOKEN": "",
    "WHATSAPP_PHONE_NUMBER_ID": "",
    "WHATSAPP_BUSINESS_ACCOUNT_ID": "",
    "WHATSAPP_APP_SECRET": "",
    "WHATSAPP_VERIFY_TOKEN": "",
}


@override_settings(**CLICK_TO_CHAT_SETTINGS)
class WhatsAppClickToChatTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.category = CourseCategory.objects.create(name="Python & AI", slug="python-ai")
        self.trainer = CustomUser.objects.create_user(
            email="trainer.ctc@example.com",
            username="trainer_ctc",
            password="TestPass123!",
            role=CustomUser.Role.TRAINER,
        )
        self.course = Course.objects.create(
            title="Python & AI + ML (100%)",
            slug="python-ai-ml",
            category=self.category,
            trainer=self.trainer,
            price="5000.00",
            is_published=True,
            content_status="PUBLISHED",
        )
        self.student = CustomUser.objects.create_user(
            email="student.ctc@example.com",
            username="student_ctc",
            password="TestPass123!",
            role=CustomUser.Role.STUDENT,
        )

    def test_click_to_chat_enabled_and_cloud_api_disabled_without_credentials(self):
        self.assertFalse(is_cloud_api_enabled())
        status = get_click_to_chat_status()
        self.assertTrue(status["enabled"])
        self.assertTrue(status["configured"])
        self.assertEqual(status["integration_type"], "click_to_chat")
        self.assertEqual(get_whatsapp_base_url(), "https://wa.me")
        self.assertEqual(get_whatsapp_number(), "919876543210")

    def test_generated_links_and_url_encoding_special_characters(self):
        general = generate_general_enquiry_link()
        course_link = generate_course_enquiry_link("Python & AI + ML / 100%")
        admission = generate_admission_enquiry_link()
        payment = generate_payment_support_link("ORD-CRS-1234ABCD")
        support = generate_technical_support_link()

        for url in (general, course_link, admission, payment, support):
            parsed = urlparse(url)
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.netloc, "wa.me")
            self.assertEqual(parsed.path, "/919876543210")
            self.assertIn("text", parse_qs(parsed.query))

        self.assertIn("Python+%26+AI+%2B+ML+%2F+100%25", course_link)
        self.assertEqual(
            parse_qs(urlparse(course_link).query)["text"][0],
            "Hello SkillCraft.AI Team, I am interested in the Python & AI + ML / 100% course. Please share the syllabus, duration and fee details.",
        )
        self.assertIn("Payment+reference%3A+ORD-CRS-1234ABCD", payment)
        self.assertIn("course", course_link.lower())
        self.assertIn("admission", admission.lower())
        self.assertIn("technical", support.lower())

    def test_missing_or_invalid_phone_number_raises_configuration_error(self):
        with override_settings(WHATSAPP_PHONE_NUMBER=""):
            status = get_click_to_chat_status()
            self.assertFalse(status["configured"])
            self.assertTrue(status["error"])
            with self.assertRaises(ClickToChatConfigurationError):
                get_whatsapp_number()
            with self.assertRaises(ClickToChatConfigurationError):
                generate_whatsapp_link("Hello")

    @patch("whatsapp_integration.client.requests.request")
    def test_zero_cloud_api_network_requests_and_disabled_otp_endpoints(self, mock_request):
        otp_result = send_otp(user=self.student, phone_number="9876543210")
        self.assertFalse(otp_result["sent"])
        with self.assertRaises(WhatsAppConfigurationError):
            WhatsAppCloudClient().validate_configuration()

        send_resp = self.client.post("/api/whatsapp/send-otp/", data="{}", content_type="application/json")
        self.assertEqual(send_resp.status_code, 503)
        hook_resp = self.client.get("/webhooks/whatsapp/")
        self.assertEqual(hook_resp.status_code, 503)
        mock_request.assert_not_called()

    def test_pages_render_click_to_chat_buttons_and_floating_fab(self):
        home_html = self.client.get("/").content.decode("utf-8")
        self.assertIn("https://wa.me/919876543210", home_html)
        self.assertIn("whatsapp-floating-btn", home_html)
        self.assertIn("background-color: #25D366", home_html)
        self.assertIn('aria-label="Chat with SkillCraft.AI on WhatsApp"', home_html)
        self.assertIn("Contact Us on WhatsApp", home_html)

        course_html = self.client.get(f"/courses/{self.course.slug}/").content.decode("utf-8")
        self.assertIn("Enquire About This Course", course_html)
        self.assertIn("https://wa.me/919876543210?text=Hello+SkillCraft.AI+Team%2C+I+am+interested+in+the+Python+%26+AI+%2B+ML", course_html)

        register_html = self.client.get("/accounts/register/").content.decode("utf-8")
        self.assertIn("WhatsApp Admission Help", register_html)

        contact_html = self.client.get("/contact/").content.decode("utf-8")
        self.assertIn("Contact on WhatsApp", contact_html)
        self.assertIn("+919876543210", contact_html)
        self.assertIn("Hello SkillCraft.AI Team, I would like to know more about your training programs.", contact_html)

        self.client.force_login(self.student)
        dash_html = self.client.get("/accounts/student/dashboard/").content.decode("utf-8")
        self.assertIn("Contact Support on WhatsApp", dash_html)

        checkout_html = self.client.get(f"/payments/checkout/course/{self.course.slug}/").content.decode("utf-8")
        self.assertIn("WhatsApp Payment Support", checkout_html)
        self.assertIn("ORD-CRS-", checkout_html)

    @override_settings(WHATSAPP_ENABLED=False)
    def test_disabled_whatsapp_hides_all_click_to_chat_buttons(self):
        self.assertEqual(generate_general_enquiry_link(), "")
        for path in ("/", f"/courses/{self.course.slug}/", "/accounts/register/", "/contact/"):
            html = self.client.get(path).content.decode("utf-8")
            self.assertNotIn("https://wa.me/", html)
            self.assertNotIn("whatsapp-floating-btn", html)

        self.client.force_login(self.student)
        dash_html = self.client.get("/accounts/student/dashboard/").content.decode("utf-8")
        self.assertNotIn("https://wa.me/", dash_html)
        checkout_html = self.client.get(f"/payments/checkout/course/{self.course.slug}/").content.decode("utf-8")
        self.assertNotIn("https://wa.me/", checkout_html)

    @patch("whatsapp_integration.client.requests.request")
    def test_admin_status_page_shows_click_to_chat_without_meta_api(self, mock_request):
        admin_user = CustomUser.objects.create_superuser(
            email="admin.ctc@example.com",
            username="admin_ctc",
            password="AdminPass123!",
        )
        self.client.force_login(admin_user)
        resp = self.client.get("/admin/whatsapp_integration/whatsappmessage/test-connection/")
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode("utf-8")
        self.assertIn("click_to_chat", body)
        self.assertIn("https://wa.me", body)
        self.assertIn("91 ****** 3210", body)
        mock_request.assert_not_called()
