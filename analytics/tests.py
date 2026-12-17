from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser
from courses.models import CourseCategory, Course
from enrollments.models import Enrollment
from payments.models import Order


class AnalyticsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.trainer = CustomUser.objects.create_user(
            email='trainer_ana@example.com',
            username='trainer_ana',
            password='Password123!',
            role=CustomUser.Role.TRAINER
        )
        self.admin = CustomUser.objects.create_superuser(
            email='admin_ana@example.com',
            username='admin_ana',
            password='Password123!'
        )
        self.student = CustomUser.objects.create_user(
            email='student_ana@example.com',
            username='student_ana',
            password='Password123!',
            role=CustomUser.Role.STUDENT
        )
        self.category = CourseCategory.objects.create(name='AI Engineering')
        self.course = Course.objects.create(
            title='Deep Learning & PyTorch',
            category=self.category,
            trainer=self.trainer,
            price=Decimal('5000.00'),
            is_published=True
        )

    def test_trainer_analytics_access(self):
        self.client.force_login(self.trainer)
        resp = self.client.get(reverse('analytics:trainer_analytics'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Deep Learning &amp; PyTorch')

    def test_admin_analytics_access(self):
        Order.objects.create(
            order_number='ORD-ANA-01',
            user=self.student,
            course=self.course,
            item_type=Order.ItemType.COURSE,
            total_amount=Decimal('5000.00'),
            status=Order.Status.COMPLETED
        )
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('analytics:admin_analytics'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '5,000')

    def test_trainer_analytics_attendance_assignments_support_advisory_and_filters(self):
        from datetime import timedelta
        from django.utils import timezone
        from enrollments.models import Enrollment
        from live_classes.models import LiveClass, LiveClassAttendance
        from assessments.models import Assignment, AssignmentSubmission
        from progress.models import CourseProgress

        enrollment = Enrollment.objects.create(
            user=self.student,
            course=self.course,
            enrollment_type=Enrollment.EnrollmentType.PAID_INDIVIDUAL,
            is_active=True,
        )
        CourseProgress.objects.create(
            user=self.student,
            course=self.course,
            completed_lessons_count=1,
            total_lessons_count=10,
            completion_percentage=Decimal('10.00'),
        )
        lc = LiveClass.objects.create(
            course=self.course,
            trainer=self.trainer,
            title='DL Live Session',
            scheduled_start_time=timezone.now(),
            meeting_link='https://meet.google.com/abc-defg-hij',
            status=LiveClass.Status.COMPLETED,
        )
        LiveClassAttendance.objects.create(
            live_class=lc,
            student=self.student,
            status=LiveClassAttendance.AttendanceStatus.ABSENT,
            marked_by=self.trainer,
        )
        assign = Assignment.objects.create(
            course=self.course,
            title='Backprop Lab',
            instructions='Implement backprop from scratch.',
            max_marks=100,
            created_by=self.trainer,
        )
        AssignmentSubmission.objects.create(
            assignment=assign,
            student=self.student,
            submission_text='Initial draft',
            marks_obtained=30,
            is_graded=True,
            graded_by=self.trainer,
        )

        # RBAC: students must be redirected away from trainer analytics
        self.client.force_login(self.student)
        denied = self.client.get(reverse('analytics:trainer_analytics'))
        self.assertEqual(denied.status_code, 302)

        # Trainer access & filtered metrics
        self.client.force_login(self.trainer)
        today = timezone.localdate()
        resp = self.client.get(
            reverse('analytics:trainer_analytics'),
            {
                'course': self.course.id,
                'start_date': (today - timedelta(days=7)).isoformat(),
                'end_date': today.isoformat(),
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_students'], 1)
        self.assertEqual(resp.context['attendance_rate'], 0.0)
        self.assertEqual(resp.context['avg_assignment_pct'], 30.0)
        self.assertGreaterEqual(resp.context['students_needing_support'], 1)
        self.assertEqual(len(resp.context['student_rows']), 1)
        self.assertTrue(resp.context['student_rows'][0]['needs_support'])

        # Advisory flag only: student enrollment must never be deactivated automatically
        enrollment.refresh_from_db()
        self.assertTrue(enrollment.is_active)

    def test_admin_analytics_revenue_split_demos_certificates_and_reports(self):
        from datetime import date, time, timedelta
        from django.utils import timezone
        from courses.models import ComboPackage
        from enrollments.models import Enrollment
        from live_classes.models import DemoBooking
        from core.models import ContactInquiry
        from certificates.models import Certificate
        from payments.models import Payment, Refund

        combo = ComboPackage.objects.create(
            title='AI Mastery Combo',
            description='Complete career track.',
            price=Decimal('20000.00'),
        )
        combo.courses.add(self.course)

        ind_order = Order.objects.create(
            order_number='ORD-ANA-IND-01',
            user=self.student,
            course=self.course,
            item_type=Order.ItemType.COURSE,
            total_amount=Decimal('5000.00'),
            status=Order.Status.COMPLETED,
        )
        Order.objects.create(
            order_number='ORD-ANA-CMB-01',
            user=self.student,
            combo_package=combo,
            item_type=Order.ItemType.COMBO,
            total_amount=Decimal('20000.00'),
            status=Order.Status.COMPLETED,
        )
        Order.objects.create(
            order_number='ORD-ANA-PND-01',
            user=self.student,
            course=self.course,
            item_type=Order.ItemType.COURSE,
            total_amount=Decimal('5000.00'),
            status=Order.Status.PENDING,
        )
        pay = Payment.objects.create(
            order=ind_order,
            user=self.student,
            amount=Decimal('5000.00'),
            status=Payment.Status.SUCCESS,
        )
        Refund.objects.create(
            payment=pay,
            amount=Decimal('5000.00'),
            reason='Test refund',
            status=Refund.Status.PROCESSED,
        )
        Enrollment.objects.create(
            user=self.student,
            course=self.course,
            enrollment_type=Enrollment.EnrollmentType.PAID_INDIVIDUAL,
            order=ind_order,
            is_active=True,
        )
        DemoBooking.objects.create(
            course=self.course,
            preferred_date=date.today(),
            preferred_time=time(10, 0),
            visitor_name='Prospect One',
            visitor_email='prospect@example.com',
            visitor_phone='9876543210',
            status=DemoBooking.Status.APPROVED,
        )
        ContactInquiry.objects.create(
            name='Enquiry Lead',
            email='lead@example.com',
            subject='Course Enquiry',
            message='Interested in Deep Learning',
            is_resolved=True,
        )
        Certificate.objects.create(
            certificate_code='SC-ANA-001',
            user=self.student,
            course=self.course,
        )

        # RBAC: non-admin trainer & student redirected away
        self.client.force_login(self.trainer)
        self.assertEqual(self.client.get(reverse('analytics:admin_analytics')).status_code, 302)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('analytics:admin_analytics')).status_code, 302)

        # Admin report assertions
        self.client.force_login(self.admin)
        today = timezone.localdate()
        resp = self.client.get(
            reverse('analytics:admin_analytics'),
            {
                'start_date': (today - timedelta(days=7)).isoformat(),
                'end_date': today.isoformat(),
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['individual_revenue'], Decimal('5000.00'))
        self.assertEqual(resp.context['combo_revenue'], Decimal('20000.00'))
        self.assertEqual(resp.context['total_revenue'], Decimal('25000.00'))
        self.assertEqual(resp.context['pending_payments_count'], 1)
        self.assertEqual(resp.context['refunds_count'], 1)
        self.assertEqual(resp.context['demo_bookings_total'], 1)
        self.assertEqual(resp.context['enquiry_count'], 1)
        self.assertEqual(resp.context['certificates_generated_count'], 1)
        self.assertTrue(len(resp.context['course_report_rows']) >= 1)
        self.assertTrue(len(resp.context['student_report_rows']) >= 1)
        self.assertContains(resp, 'Deep Learning &amp; PyTorch')

    def test_public_health_endpoint_secret_redaction_slow_request_and_admin_observability_retries(self):
        from unittest.mock import patch
        from django.core import mail
        from django.test import RequestFactory, override_settings
        from django.http import HttpResponse
        from analytics.models import ApplicationErrorLog, ObservabilityAlertConfig
        from analytics.observability import redact_sensitive_text
        from analytics.middleware import ObservabilityMiddleware
        from core.models import Notification

        with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
            # 1. Public health probe exposes only sanitized metadata
            h_resp = self.client.get(reverse('health'))
            self.assertEqual(h_resp.status_code, 200)
            h_data = h_resp.json()
            self.assertEqual(h_data['status'], 'ok')
            self.assertEqual(h_data['database'], 'connected')
            self.assertIn('latency_ms', h_data)
            self.assertNotIn('PASSWORD', str(h_data))

            # 2. RBAC: student & trainer redirected from system-health dashboard
            self.client.force_login(self.student)
            self.assertEqual(self.client.get(reverse('analytics:system_health')).status_code, 302)
            self.client.force_login(self.trainer)
            self.assertEqual(self.client.get(reverse('analytics:system_health')).status_code, 302)

            # 3. Secret redaction scrubs DB passwords, tokens, and API keys
            raw = "Failed connecting postgres://dbuser:SuperSecretPass99@db.host:5432/app with bearer=tok_abc123 key AIzaSyD1234567890abcd &token=xyz999"
            cleaned = redact_sensitive_text(raw)
            self.assertNotIn('SuperSecretPass99', cleaned)
            self.assertNotIn('tok_abc123', cleaned)
            self.assertNotIn('AIzaSyD1234567890abcd', cleaned)
            self.assertNotIn('xyz999', cleaned)
            self.assertIn('[REDACTED]', cleaned)

            # 4. Middleware captures slow request and unhandled exceptions safely
            cfg = ObservabilityAlertConfig.get_active()
            cfg.slow_request_threshold_ms = 100
            cfg.save()
            rf = RequestFactory()
            req = rf.get('/courses/?token=secretQueryVal')
            with patch('analytics.middleware.time.monotonic', side_effect=[1.0, 1.25]):
                mw = ObservabilityMiddleware(lambda r: HttpResponse('ok'))
                mw(req)
            self.assertTrue(
                ApplicationErrorLog.objects.filter(level=ApplicationErrorLog.Level.SLOW_REQUEST).exists()
            )
            mw_err = ObservabilityMiddleware(lambda r: HttpResponse('ok'))
            mw_err.process_exception(req, RuntimeError('Failure with password=MySecret123'))
            err_row = ApplicationErrorLog.objects.filter(level=ApplicationErrorLog.Level.ERROR).first()
            self.assertIsNotNone(err_row)
            self.assertNotIn('MySecret123', err_row.message)

            # 5. Webhook invalid JSON & invalid signature log WEBHOOK_FAILURE safely
            import os
            from live_classes.models import LiveClassProviderConfig
            LiveClassProviderConfig.objects.create(provider='ZOOM', is_enabled=True)
            wh_resp = self.client.post(
                reverse('live_classes:provider_webhook', kwargs={'provider': 'ZOOM'}),
                data='not-valid-json',
                content_type='application/json',
            )
            self.assertEqual(wh_resp.status_code, 400)
            with patch.dict(os.environ, {'ZOOM_WEBHOOK_SECRET': 'unit_test_secret_val'}):
                sig_resp = self.client.post(
                    reverse('live_classes:provider_webhook', kwargs={'provider': 'ZOOM'}),
                    data='{}',
                    content_type='application/json',
                    HTTP_X_SIGNATURE='bad_sig',
                )
                self.assertEqual(sig_resp.status_code, 401)
            self.assertTrue(
                ApplicationErrorLog.objects.filter(
                    level=ApplicationErrorLog.Level.WEBHOOK_FAILURE,
                    source='live_classes.meeting_webhook',
                ).exists()
            )

            # 6. Admin system-health dashboard, error resolution & notification retry
            failed_notif = Notification.objects.create(
                user=self.student,
                title='Class Reminder',
                message='Join live session',
                email_sent=False,
                email_error='SMTP temporary error',
            )
            self.client.force_login(self.admin)
            dash = self.client.get(reverse('analytics:system_health'))
            self.assertEqual(dash.status_code, 200)
            self.assertContains(dash, 'SMTP temporary error')

            retry_resp = self.client.post(
                reverse('analytics:system_health'),
                {'action': 'retry_notification', 'notif_id': failed_notif.id},
            )
            self.assertEqual(retry_resp.status_code, 302)
            failed_notif.refresh_from_db()
            self.assertTrue(failed_notif.email_sent)
            self.assertEqual(failed_notif.email_error, '')
            self.assertTrue(len(mail.outbox) >= 1)

            res_resp = self.client.post(
                reverse('analytics:system_health'),
                {'action': 'resolve_error', 'error_id': err_row.id},
            )
            self.assertEqual(res_resp.status_code, 302)
            err_row.refresh_from_db()
            self.assertTrue(err_row.is_resolved)


class ConversionFunnelAndSeoAnalyticsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_superuser(
            email='admin_funnel@example.com',
            username='admin_funnel',
            password='Password123!',
        )

    def test_landing_cta_tracking_and_admin_funnel_dashboard(self):
        import json
        from analytics.models import LandingConversionEvent

        home_resp = self.client.get(reverse('core:home') + '?utm_source=linkedin_phase_a')
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, '<link rel="manifest" href="/manifest.json">')
        self.assertContains(home_resp, '<link rel="canonical"')

        cta_resp = self.client.post(
            reverse('analytics:track_cta'),
            data=json.dumps({
                'cta_label': 'explore_courses',
                'page_path': '/',
                'utm_source': 'linkedin_phase_a',
            }),
            content_type='application/json',
        )
        self.assertEqual(cta_resp.status_code, 200)

        self.assertTrue(
            LandingConversionEvent.objects.filter(
                event_type=LandingConversionEvent.EventType.PAGE_VIEW,
                utm_source='linkedin_phase_a',
            ).exists()
        )
        self.assertTrue(
            LandingConversionEvent.objects.filter(
                event_type=LandingConversionEvent.EventType.CTA_CLICK,
                cta_label='explore_courses',
            ).exists()
        )

        self.client.force_login(self.admin)
        dash = self.client.get(reverse('analytics:admin_analytics'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, 'Landing Page &amp; Acquisition Conversion Funnel')
        self.assertContains(dash, 'linkedin_phase_a')

    def test_monthly_financial_summary_and_csv_export(self):
        from payments.models import Payment, Refund
        from core.models import SecurityAuditLog

        student = CustomUser.objects.create_user(
            email='fin_stu@example.com', username='fin_stu', password='Password123!', role=CustomUser.Role.STUDENT
        )
        trainer = CustomUser.objects.create_user(
            email='fin_tr@example.com', username='fin_tr', password='Password123!', role=CustomUser.Role.TRAINER
        )
        cat = CourseCategory.objects.create(name='Finance AI')
        course = Course.objects.create(
            title='Finance GenAI Course', category=cat, trainer=trainer, price=Decimal('5000.00'), is_published=True
        )
        order = Order.objects.create(
            order_number='ORD-FIN-100',
            user=student,
            course=course,
            item_type=Order.ItemType.COURSE,
            original_amount=Decimal('5000.00'),
            discount_amount=Decimal('500.00'),
            applied_code='SAVE500',
            total_amount=Decimal('4500.00'),
            status=Order.Status.COMPLETED,
        )
        pay = Payment.objects.create(
            order=order, user=student, amount=Decimal('4500.00'), status=Payment.Status.SUCCESS
        )
        Refund.objects.create(payment=pay, amount=Decimal('500.00'), reason='Partial credit')

        self.client.force_login(self.admin)
        dash = self.client.get(reverse('analytics:admin_analytics'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, 'Monthly Financial &amp; Revenue Summary')
        self.assertContains(dash, '4,000')

        csv_resp = self.client.get(reverse('analytics:admin_analytics') + '?export=financial_csv')
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn('text/csv', csv_resp['Content-Type'])
        csv_body = csv_resp.content.decode('utf-8')
        self.assertIn('ORD-FIN-100', csv_body)
        self.assertIn('SAVE500', csv_body)
        self.assertTrue(SecurityAuditLog.objects.filter(action='FINANCIAL_LEDGER_EXPORTED', actor=self.admin).exists())
