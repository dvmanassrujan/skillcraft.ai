from unittest.mock import patch
from django.core import mail
from django.test import TestCase, Client
from django.urls import reverse
from accounts.models import CustomUser
from courses.models import CourseCategory, Course
from enrollments.models import Enrollment
from .models import ContactInquiry, FAQItem, SiteConfiguration, Notification, SupportTicket, SupportTicketReply
from .notifications import NotificationService


class CorePagesTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_public_pages_load_cleanly(self):
        pages = ['core:home', 'core:about', 'core:about_trainer', 'core:contact', 'core:faq', 'core:privacy', 'core:terms']
        for page_name in pages:
            resp = self.client.get(reverse(page_name))
            self.assertEqual(resp.status_code, 200)

    def test_about_trainer_and_contact_display_verified_details(self):
        resp_home = self.client.get(reverse('core:home'))
        html_h = resp_home.content.decode('utf-8')
        self.assertIn('Chilukur Vishnu Nandan', html_h)
        self.assertIn('CEO', html_h)
        self.assertIn('Trainer', html_h)
        self.assertIn('SkillCraftAIHub@gmail.com', html_h)

        resp_trainer = self.client.get(reverse('core:about_trainer'))
        html_t = resp_trainer.content.decode('utf-8')
        self.assertIn('Chilukur Vishnu Nandan', html_t)
        self.assertIn('Trainer', html_t)
        self.assertIn('CEO', html_t)
        self.assertIn('6363023483', html_t)
        self.assertIn('SkillCraftAIHub@gmail.com', html_t)
        self.assertIn('https://www.instagram.com/skillcraftaihub', html_t)
        self.assertIn('https://www.youtube.com/@vishnunandan2870', html_t)
        self.assertIn('MS Ramaiah University of Applied Sciences', html_t)
        self.assertIn('Transvision Software', html_t)
        self.assertIn('Techriod Solution', html_t)

        resp_contact = self.client.get(reverse('core:contact'))
        html_c = resp_contact.content.decode('utf-8')
        self.assertIn('Chilukur Vishnu Nandan', html_c)
        self.assertIn('CEO', html_c)
        self.assertIn('SkillCraftAIHub@gmail.com', html_c)
        self.assertIn('SkillCraftAIHub2026@gmail.com', html_c)
        self.assertIn('https://www.instagram.com/skillcraftaihub', html_c)
        self.assertIn('https://www.youtube.com/@vishnunandan2870', html_c)
        self.assertIn('Upstairs, Chilukur Cellulars', html_c)
        self.assertIn('Kalamma Street', html_c)
        self.assertIn('583101', html_c)

    def test_admin_can_update_site_configuration_student_blocked(self):
        student = CustomUser.objects.create_user(email='s_cfg@example.com', username='s_cfg', password='Password123!')
        admin = CustomUser.objects.create_superuser(email='a_cfg@example.com', username='a_cfg', password='Password123!')

        self.client.force_login(student)
        resp_s = self.client.get(reverse('core:manage_site_config'))
        self.assertNotEqual(resp_s.status_code, 200)

        self.client.force_login(admin)
        resp_a = self.client.get(reverse('core:manage_site_config'))
        self.assertEqual(resp_a.status_code, 200)

    def test_contact_form_submission(self):
        resp = self.client.post(reverse('core:contact'), {
            'name': 'Devin Student',
            'email': 'devin@example.com',
            'phone': '+91 9876543210',
            'subject': 'Inquiry about Combo Package',
            'message': 'Does the ₹20,000 combo package include lifetime access to the Agentic AI course?'
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(ContactInquiry.objects.filter(email='devin@example.com').exists())


class NotificationCentreTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.trainer = CustomUser.objects.create_user(
            email='tr_notif@example.com', username='tr_notif', password='Password123!', role=CustomUser.Role.TRAINER
        )
        self.student1 = CustomUser.objects.create_user(
            email='st1_notif@example.com', username='st1_notif', password='Password123!', role=CustomUser.Role.STUDENT
        )
        self.student2 = CustomUser.objects.create_user(
            email='st2_notif@example.com', username='st2_notif', password='Password123!', role=CustomUser.Role.STUDENT
        )
        cat = CourseCategory.objects.create(name='Notif AI')
        self.course = Course.objects.create(title='Notif Python', category=cat, trainer=self.trainer, is_published=True)
        Enrollment.objects.create(user=self.student1, course=self.course, is_active=True)

    def test_broadcast_email_failure_handling_and_isolation(self):
        # Student cannot access manage_notifications
        self.client.force_login(self.student1)
        self.assertNotEqual(self.client.get(reverse('core:manage_notifications')).status_code, 200)

        # Trainer dispatches course announcement with email
        self.client.force_login(self.trainer)
        mail.outbox = []
        resp = self.client.post(reverse('core:manage_notifications'), {
            'title': 'Live Session Tonight',
            'message': 'Join at 7 PM for live debugging.',
            'category': Notification.Category.LIVE_CLASS,
            'course_id': self.course.id,
            'action_url': '/live-classes/',
            'send_email': 'on',
        })
        self.assertEqual(resp.status_code, 302)

        # Only enrolled student1 receives cohort notification and email
        n1 = Notification.objects.filter(user=self.student1, title='Live Session Tonight').first()
        self.assertIsNotNone(n1)
        self.assertTrue(n1.email_sent)
        self.assertEqual(len(mail.outbox), 1)
        self.assertFalse(Notification.objects.filter(user=self.student2, title='Live Session Tonight').exists())

        # Student2 cannot mark student1's notification read
        self.client.force_login(self.student2)
        self.assertEqual(
            self.client.post(reverse('core:mark_notification_read', kwargs={'notif_id': n1.id})).status_code,
            404,
        )

        # Student1 sees unread count in context, opens notification, marks read
        self.client.force_login(self.student1)
        inbox = self.client.get(reverse('core:notifications'))
        self.assertEqual(inbox.status_code, 200)
        self.assertGreaterEqual(inbox.context['UNREAD_NOTIFICATIONS_COUNT'], 1)
        self.client.post(reverse('core:mark_notification_read', kwargs={'notif_id': n1.id}))
        n1.refresh_from_db()
        self.assertTrue(n1.is_read)

        # Email dispatch failure does not crash and stores error cleanly
        with patch('core.notifications.send_email_detailed', return_value={'sent': False, 'message_id': '', 'error': 'SMTP rejected'}):
            failed_notif = NotificationService.notify(
                user=self.student2,
                category=Notification.Category.SUPPORT,
                title='Ticket Update',
                message='Testing graceful failure.',
                send_email=True,
            )
        self.assertFalse(failed_notif.email_sent)
        self.assertIn('SMTP rejected', failed_notif.email_error)


class SupportTicketTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.student1 = CustomUser.objects.create_user(
            email='tkt_s1@example.com', username='tkt_s1', password='Password123!', role=CustomUser.Role.STUDENT
        )
        self.student2 = CustomUser.objects.create_user(
            email='tkt_s2@example.com', username='tkt_s2', password='Password123!', role=CustomUser.Role.STUDENT
        )
        self.admin = CustomUser.objects.create_superuser(
            email='tkt_admin@example.com', username='tkt_admin', password='Password123!'
        )

    def test_support_ticket_creation_staff_resolution_and_isolation(self):
        self.client.force_login(self.student1)
        resp = self.client.post(reverse('core:support_list'), {
            'category': SupportTicket.Category.VIDEO_PLAYBACK,
            'priority': SupportTicket.Priority.HIGH,
            'subject': 'Lesson video playback buffering on lesson 2',
            'description': 'Video stalls after 3 minutes when switching resolution.',
        })
        self.assertEqual(resp.status_code, 302)
        ticket = SupportTicket.objects.get(user=self.student1)
        self.assertTrue(ticket.ticket_id.startswith('TKT-'))
        self.assertEqual(ticket.status, SupportTicket.Status.OPEN)

        # Student2 cannot view or reply to Student1's ticket
        self.client.force_login(self.student2)
        self.assertEqual(
            self.client.get(reverse('core:support_detail', kwargs={'ticket_id': ticket.ticket_id})).status_code,
            404,
        )

        # Admin responds & resolves ticket -> creates notification + email
        self.client.force_login(self.admin)
        mail.outbox = []
        reply_resp = self.client.post(reverse('core:support_detail', kwargs={'ticket_id': ticket.ticket_id}), {
            'message': 'Cleared stream cache and verified YouTube embed permissions.',
            'status': SupportTicket.Status.RESOLVED,
        })
        self.assertEqual(reply_resp.status_code, 302)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, SupportTicket.Status.RESOLVED)
        self.assertEqual(ticket.replies.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(Notification.objects.filter(user=self.student1, category=Notification.Category.SUPPORT).exists())


class PhaseAEnterpriseInfrastructureTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_superuser(
            email='admin_ops@example.com', username='admin_ops', password='Password123!'
        )
        self.student = CustomUser.objects.create_user(
            email='stu_ops@example.com', username='stu_ops', password='Password123!', role=CustomUser.Role.STUDENT
        )
        self.trainer = CustomUser.objects.create_user(
            email='tr_ops@example.com', username='tr_ops', password='Password123!', role=CustomUser.Role.TRAINER
        )
        self.cat = CourseCategory.objects.create(name='SEO & PWA AI')
        self.course = Course.objects.create(
            title='Agentic AI Masterclass',
            slug='agentic-ai-masterclass',
            category=self.cat,
            trainer=self.trainer,
            tagline='Hands-on Agentic Workflows',
            is_published=True,
        )

    def test_pwa_and_seo_endpoints_and_course_jsonld(self):
        manifest = self.client.get('/manifest.json')
        self.assertEqual(manifest.status_code, 200)
        self.assertIn('application/manifest+json', manifest['Content-Type'])
        data = manifest.json()
        self.assertEqual(data['display'], 'standalone')
        self.assertEqual(len(data['icons']), 2)

        sw = self.client.get('/sw.js')
        self.assertEqual(sw.status_code, 200)
        self.assertIn('javascript', sw['Content-Type'])
        self.assertIn("skillcraft-ai-hub-v2", sw.content.decode('utf-8'))

        robots = self.client.get('/robots.txt')
        self.assertEqual(robots.status_code, 200)
        self.assertIn('Sitemap:', robots.content.decode('utf-8'))
        self.assertIn('Disallow: /operations/', robots.content.decode('utf-8'))

        sitemap = self.client.get('/sitemap.xml')
        self.assertEqual(sitemap.status_code, 200)
        xml_body = sitemap.content.decode('utf-8')
        self.assertIn('<urlset', xml_body)
        self.assertIn('/courses/agentic-ai-masterclass/', xml_body)

        course_resp = self.client.get(reverse('courses:detail', kwargs={'slug': self.course.slug}))
        self.assertEqual(course_resp.status_code, 200)
        self.assertContains(course_resp, '"@type": "Course"')
        self.assertContains(course_resp, 'Agentic AI Masterclass')

    def test_n8n_automation_idempotency_redaction_and_inbound_hmac(self):
        import hashlib
        import hmac
        import json
        from django.test import override_settings
        from core.automation import N8nAutomationService
        from core.models import AutomationEventLog, SecurityAuditLog

        # Standby mode records SKIPPED event and redacts credential-like keys
        with patch.dict('os.environ', {'N8N_ENABLED': 'False', 'N8N_WEBHOOK_URL': '', 'N8N_WEBHOOK_SECRET': ''}, clear=False):
            ev = N8nAutomationService.emit(
                'enquiry.created',
                'idem-test-001',
                {'email': 'lead@example.com', 'password': 'PlaintextSecretPassword!', 'note': 'Interested'},
            )
            self.assertIsNotNone(ev)
            self.assertEqual(ev.status, AutomationEventLog.Status.SKIPPED)
            self.assertEqual(ev.payload['password'], '[REDACTED]')

        # Enabled mode delivers once and suppresses duplicate SENT emits by idempotency key
        class FakeResp:
            status_code = 200
            text = 'ok'

        with patch.dict(
            'os.environ',
            {'N8N_ENABLED': 'True', 'N8N_WEBHOOK_URL': 'https://n8n.example.com/webhook/lms', 'N8N_WEBHOOK_SECRET': 'supersecret123'},
            clear=False,
        ), patch('core.automation.requests.post', return_value=FakeResp()) as mock_post:
            ev1 = N8nAutomationService.emit('payment.confirmed', 'idem-pay-001', {'amount': '5000'})
            ev2 = N8nAutomationService.emit('payment.confirmed', 'idem-pay-001', {'amount': '5000'})
            self.assertEqual(mock_post.call_count, 1)
            self.assertEqual(ev1.id, ev2.id)
            self.assertEqual(ev1.status, AutomationEventLog.Status.SENT)

            # Inbound webhook rejects wrong signature and accepts valid HMAC
            bad_resp = self.client.post(
                reverse('n8n_inbound_webhook'),
                data=b'{"idempotency_key":"idem-pay-001","delivery_status":"FAILED"}',
                content_type='application/json',
                HTTP_X_SKILLCRAFT_SIGNATURE='bad-sig',
            )
            self.assertEqual(bad_resp.status_code, 403)
            self.assertTrue(SecurityAuditLog.objects.filter(action='N8N_WEBHOOK_UNAUTHORIZED', status=SecurityAuditLog.Status.DENIED).exists())

            payload_bytes = json.dumps({'idempotency_key': 'idem-pay-001', 'delivery_status': 'SENT'}).encode('utf-8')
            good_sig = hmac.new(b'supersecret123', payload_bytes, hashlib.sha256).hexdigest()
            ok_resp = self.client.post(
                reverse('n8n_inbound_webhook'),
                data=payload_bytes,
                content_type='application/json',
                HTTP_X_SKILLCRAFT_SIGNATURE=good_sig,
            )
            self.assertEqual(ok_resp.status_code, 200)
            self.assertTrue(SecurityAuditLog.objects.filter(action='N8N_WEBHOOK_CALLBACK', status=SecurityAuditLog.Status.SUCCESS).exists())

    def test_backup_service_command_audit_and_operations_rbac(self):
        import os
        from io import StringIO
        from pathlib import Path
        from django.conf import settings
        from django.core.management import call_command
        from core.models import DatabaseBackupRecord, SecurityAuditLog

        # Student denied admin operations hub
        self.client.force_login(self.student)
        self.assertNotEqual(self.client.get(reverse('core:admin_operations')).status_code, 200)

        # Admin can view operations hub and trigger verified backup
        self.client.force_login(self.admin)
        get_resp = self.client.get(reverse('core:admin_operations'))
        self.assertEqual(get_resp.status_code, 200)

        created_files = []
        try:
            out = StringIO()
            call_command('backup_database', '--notes', 'Unit test backup', stdout=out)
            self.assertIn('verified=True', out.getvalue())

            rec = DatabaseBackupRecord.objects.first()
            self.assertIsNotNone(rec)
            self.assertTrue(rec.verified)
            self.assertGreater(rec.file_size_bytes, 0)
            self.assertEqual(len(rec.sha256_checksum), 64)
            created_files.append(Path(settings.BASE_DIR) / rec.file_path)

            post_resp = self.client.post(reverse('core:admin_operations'), {
                'operation': 'create_backup',
                'notes': 'UI triggered backup',
            })
            self.assertEqual(post_resp.status_code, 302)
            self.assertTrue(SecurityAuditLog.objects.filter(action='DATABASE_BACKUP_CREATED', actor=self.admin).exists())
            for r in DatabaseBackupRecord.objects.all():
                created_files.append(Path(settings.BASE_DIR) / r.file_path)
        finally:
            for p in created_files:
                if p.exists():
                    os.remove(p)

    def test_student_enquiry_crm_pipeline_and_permissions(self):
        from core.models import SecurityAuditLog

        inq = ContactInquiry.objects.create(
            name='Priya Lead',
            email=self.student.email,
            phone='+91 9000012345',
            subject='Interested in AI Combo',
            message='Please share weekend schedule details.',
        )
        # Student cannot access CRM
        self.client.force_login(self.student)
        self.assertNotEqual(self.client.get(reverse('core:enquiry_crm')).status_code, 200)

        # Admin opens CRM and advances lead stage
        self.client.force_login(self.admin)
        crm_page = self.client.get(reverse('core:enquiry_crm'))
        self.assertEqual(crm_page.status_code, 200)
        self.assertContains(crm_page, 'Priya Lead')
        self.assertContains(crm_page, 'Registered Account')

        upd = self.client.post(reverse('core:enquiry_crm'), {
            'inquiry_id': inq.id,
            'lead_status': ContactInquiry.LeadStatus.ENROLLED,
            'interested_course_id': str(self.course.id),
            'assigned_to_id': str(self.trainer.id),
            'counselor_notes': 'Completed demo and enrolled cleanly.',
        })
        self.assertEqual(upd.status_code, 302)
        inq.refresh_from_db()
        self.assertEqual(inq.lead_status, ContactInquiry.LeadStatus.ENROLLED)
        self.assertTrue(inq.is_resolved)
        self.assertEqual(inq.interested_course, self.course)
        self.assertTrue(SecurityAuditLog.objects.filter(action='ENQUIRY_CRM_UPDATED', target_id=str(inq.id)).exists())

    def test_multilingual_i18n_switcher_and_rbac_denial_audit_logs(self):
        from core.models import SecurityAuditLog

        # Telugu switch via Django set_language
        resp_te = self.client.post(reverse('set_language'), {'language': 'te', 'next': '/'}, follow=True)
        self.assertEqual(resp_te.status_code, 200)
        body_te = resp_te.content.decode('utf-8')
        self.assertIn('<html lang="te">', body_te)
        self.assertIn('హోమ్', body_te)

        # Kannada switch via Django set_language
        resp_kn = self.client.post(reverse('set_language'), {'language': 'kn', 'next': '/'}, follow=True)
        self.assertEqual(resp_kn.status_code, 200)
        body_kn = resp_kn.content.decode('utf-8')
        self.assertIn('<html lang="kn">', body_kn)
        self.assertIn('ಮುಖಪುಟ', body_kn)

        # Switch back to English cleanly
        resp_en = self.client.post(reverse('set_language'), {'language': 'en', 'next': '/'}, follow=True)
        self.assertEqual(resp_en.status_code, 200)
        self.assertIn('Home', resp_en.content.decode('utf-8'))

        # Student denied admin route records RBAC_PERMISSION_DENIED audit entry
        self.client.force_login(self.student)
        denied = self.client.get(reverse('core:admin_operations'))
        self.assertNotEqual(denied.status_code, 200)
        self.assertTrue(
            SecurityAuditLog.objects.filter(
                action='RBAC_PERMISSION_DENIED',
                actor=self.student,
                status=SecurityAuditLog.Status.DENIED,
            ).exists()
        )

    def test_support_review_and_attendance_governance_audit_hooks(self):
        from django.utils import timezone
        from courses.models import CourseReview
        from live_classes.models import LiveClass
        from core.models import AutomationEventLog, SecurityAuditLog, SupportTicket

        # 1. Support ticket creation & resolution logs audit + n8n events
        self.client.force_login(self.student)
        create_t = self.client.post(reverse('core:support_list'), {
            'category': SupportTicket.Category.TECHNICAL,
            'priority': SupportTicket.Priority.HIGH,
            'course_id': str(self.course.id),
            'subject': 'Video playback stutter',
            'description': 'Lesson 2 buffers on mobile.',
        })
        self.assertEqual(create_t.status_code, 302)
        ticket = SupportTicket.objects.get(subject='Video playback stutter')
        self.assertTrue(SecurityAuditLog.objects.filter(action='SUPPORT_TICKET_CREATED', target_id=ticket.ticket_id).exists())
        self.assertTrue(AutomationEventLog.objects.filter(event_type='support.ticket_created').exists())

        self.client.force_login(self.admin)
        self.client.post(reverse('core:support_detail', kwargs={'ticket_id': ticket.ticket_id}), {
            'message': 'Resolved CDN cache header.',
            'status': SupportTicket.Status.RESOLVED,
        })
        self.assertTrue(SecurityAuditLog.objects.filter(action='SUPPORT_TICKET_UPDATED', target_id=ticket.ticket_id).exists())
        self.assertTrue(AutomationEventLog.objects.filter(event_type='support.ticket_updated').exists())

        # 2. Course review moderation logs REVIEW_MODERATED
        rev = CourseReview.objects.create(course=self.course, user=self.student, rating=5, comment='Great!', is_approved=False)
        self.client.post(reverse('courses:moderate_reviews'), {'action': 'approve', 'review_id': rev.id})
        self.assertTrue(SecurityAuditLog.objects.filter(action='REVIEW_MODERATED', target_id=str(rev.id)).exists())

        # 3. Live class attendance logs ATTENDANCE_MARKED
        lc = LiveClass.objects.create(
            course=self.course,
            trainer=self.trainer,
            title='Governance Attendance Check',
            scheduled_start_time=timezone.now(),
            meeting_link='https://meet.google.com/gov-chk-01',
        )
        self.client.force_login(self.trainer)
        att_resp = self.client.post(reverse('live_classes:mark_attendance', kwargs={'class_id': lc.id}), {})
        self.assertEqual(att_resp.status_code, 302)
        self.assertTrue(SecurityAuditLog.objects.filter(action='ATTENDANCE_MARKED', target_id=str(lc.id)).exists())

    def test_whatsapp_opt_in_profiles_and_trainer_broadcast_controls(self):
        from datetime import timedelta
        from django.utils import timezone
        from enrollments.models import Enrollment
        from live_classes.models import LiveClass
        from core.models import AutomationEventLog

        opted_out_student = CustomUser.objects.create_user(
            email='wa_out@example.com',
            username='wa_out',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
            phone_number='+91 9000000001',
            whatsapp_number='+91 9000000001',
            whatsapp_opt_in=False,
        )
        self.assertEqual(opted_out_student.effective_whatsapp_number, '')

        # Student updates WhatsApp number and opts in via Student Profile
        self.client.force_login(self.student)
        prof_resp = self.client.post(reverse('accounts:profile'), {
            'first_name': 'Asha',
            'last_name': 'Learner',
            'phone_number': '+91 9876500001',
            'whatsapp_number': '+91 9876543210',
            'whatsapp_opt_in': 'on',
            'headline': 'AI Student',
            'timezone': 'Asia/Kolkata',
            'reminder_minutes_before': 30,
        })
        self.assertEqual(prof_resp.status_code, 302)
        self.student.refresh_from_db()
        self.assertTrue(self.student.whatsapp_opt_in)
        self.assertEqual(self.student.effective_whatsapp_number, '+91 9876543210')

        notif_page = self.client.get(reverse('core:notifications'))
        self.assertEqual(notif_page.status_code, 200)
        self.assertContains(notif_page, '+91 9876543210')

        # Enroll both students in course
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        Enrollment.objects.create(user=opted_out_student, course=self.course, is_active=True)

        # Trainer updates WhatsApp number & preference via Trainer Profile
        self.client.force_login(self.trainer)
        tr_prof = self.client.post(reverse('accounts:profile'), {
            'timezone': 'Asia/Kolkata',
            'reminder_minutes_before': 15,
            'whatsapp_number': '+91 6363023483',
            'whatsapp_opt_in': 'on',
        })
        self.assertEqual(tr_prof.status_code, 302)
        self.trainer.refresh_from_db()
        self.assertEqual(self.trainer.effective_whatsapp_number, '+91 6363023483')

        # Trainer dispatches WhatsApp-enabled broadcast announcement -> includes ONLY opted-in student
        bc_resp = self.client.post(reverse('core:manage_notifications'), {
            'title': 'Live AI Bootcamp Tonight',
            'message': 'Join at 7 PM IST.',
            'category': Notification.Category.ANNOUNCEMENT,
            'course_id': str(self.course.id),
            'send_whatsapp': 'on',
        })
        self.assertEqual(bc_resp.status_code, 302)
        bc_ev = AutomationEventLog.objects.filter(event_type='announcement.whatsapp_broadcast').first()
        self.assertIsNotNone(bc_ev)
        wa_numbers = [r['whatsapp_number'] for r in bc_ev.payload.get('recipients', [])]
        self.assertEqual(wa_numbers, ['+91 9876543210'])

        # Trainer triggers Live Class reminder -> emits live_class.reminder with opted-in numbers & trainer WhatsApp
        lc = LiveClass.objects.create(
            course=self.course,
            trainer=self.trainer,
            title='WhatsApp Reminder Class',
            scheduled_start_time=timezone.now() + timedelta(hours=2),
            meeting_link='https://meet.google.com/wa-class-01',
        )
        rem_resp = self.client.post(reverse('live_classes:remind', kwargs={'class_id': lc.id}), {'reminder_window_minutes': '30'})
        self.assertEqual(rem_resp.status_code, 302)
        rem_ev = AutomationEventLog.objects.filter(event_type='live_class.reminder').first()
        self.assertIsNotNone(rem_ev)
        self.assertEqual(rem_ev.payload.get('trainer_whatsapp'), '+91 6363023483')
        self.assertEqual([r['whatsapp_number'] for r in rem_ev.payload.get('recipients', [])], ['+91 9876543210'])

    def test_advanced_features_18_to_25_end_to_end_coverage(self):
        from datetime import timedelta
        from io import StringIO
        from django.core.management import call_command
        from django.utils import timezone
        from enrollments.models import Enrollment
        from live_classes.models import LiveClass
        from courses.models import CourseReview
        from assessments.models import Quiz, QuizQuestion
        from core.backup_service import BackupService
        from core.models import AutomationEventLog, DatabaseBackupRecord, SecurityAuditLog

        # #18 Cron command sends upcoming live class reminders once cleanly
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        self.student.whatsapp_number = '+91 9988776655'
        self.student.whatsapp_opt_in = True
        self.student.save(update_fields=['whatsapp_number', 'whatsapp_opt_in'])

        LiveClass.objects.create(
            course=self.course,
            trainer=self.trainer,
            title='Automated Cron Session',
            scheduled_start_time=timezone.now() + timedelta(minutes=25),
            meeting_link='https://meet.google.com/cron-room-1',
        )
        cmd_out = StringIO()
        call_command('send_upcoming_class_reminders', '--window-minutes', '60', stdout=cmd_out)
        self.assertIn('Dispatched 1 scheduled live class reminder', cmd_out.getvalue())
        self.assertTrue(AutomationEventLog.objects.filter(event_type='live_class.reminder', idempotency_key__startswith='live_class_cron:').exists())

        # Second cron run skips duplicates
        cmd_out2 = StringIO()
        call_command('send_upcoming_class_reminders', '--window-minutes', '60', stdout=cmd_out2)
        self.assertIn('Dispatched 0 scheduled', cmd_out2.getvalue())

        # #19 Backup retention preserves newest 3 backups and prunes expired older records
        for idx in range(4):
            rec = DatabaseBackupRecord.objects.create(
                engine='sqlite', file_path=f'backups/nonexistent_old_{idx}.sqlite3', file_size_bytes=10, sha256_checksum='a' * 64, verified=True
            )
            DatabaseBackupRecord.objects.filter(id=rec.id).update(created_at=timezone.now() - timedelta(days=30 + idx))
        pruned = BackupService.prune_old_backups(retention_days=14)
        self.assertEqual(pruned, 1)

        # #20 + #25 Student submits quiz, submits & reports review -> audit logs recorded + JSON-LD AggregateRating rendered
        qz = Quiz.objects.create(course=self.course, title='SEO Audit Quiz', time_limit_minutes=10)
        q = QuizQuestion.objects.create(quiz=qz, question_text='1+1?', option_a='2', option_b='3', option_c='4', option_d='5', correct_option='A')
        self.client.force_login(self.student)
        self.client.post(reverse('assessments:quiz_attempt', kwargs={'quiz_id': qz.id}), {f'question_{q.id}': 'A'})
        self.assertTrue(SecurityAuditLog.objects.filter(action='QUIZ_SUBMITTED', actor=self.student).exists())

        self.client.post(reverse('courses:add_review', kwargs={'slug': self.course.slug}), {'rating': 5, 'comment': 'Clear hands-on projects!'})
        self.assertTrue(SecurityAuditLog.objects.filter(action='REVIEW_SUBMITTED', actor=self.student).exists())
        rev = CourseReview.objects.get(course=self.course, user=self.student)
        self.client.post(reverse('courses:report_review', kwargs={'review_id': rev.id}), {'reason': 'Test flag'})
        self.assertTrue(SecurityAuditLog.objects.filter(action='REVIEW_REPORTED', actor=self.student).exists())

        detail_resp = self.client.get(reverse('courses:detail', kwargs={'slug': self.course.slug}))
        self.assertContains(detail_resp, '"@type": "AggregateRating"')
        self.assertContains(detail_resp, 'Student Reviews (1)')

        # #21 Admin Role Governance panel promotes user safely and blocks self-modification
        promo_user = CustomUser.objects.create_user(email='promo_u@example.com', username='promo_u', password='Password123!')
        self.client.force_login(self.admin)
        self.client.post(reverse('core:admin_operations'), {
            'operation': 'update_user_role',
            'user_id': promo_user.id,
            'role': CustomUser.Role.TRAINER,
        })
        promo_user.refresh_from_db()
        self.assertEqual(promo_user.role, CustomUser.Role.TRAINER)
        self.assertTrue(SecurityAuditLog.objects.filter(action='USER_ROLE_CHANGED', target_id=str(promo_user.id)).exists())

        # #22 PWA offline route & install prompt + #24 EducationalOrganization schema + #23 expanded i18n
        offline_resp = self.client.get('/offline/')
        self.assertEqual(offline_resp.status_code, 200)
        self.assertContains(offline_resp, 'You Are Currently Offline')
        self.assertIn('/offline/', self.client.get('/sw.js').content.decode('utf-8'))

        home_resp = self.client.get('/')
        self.assertContains(home_resp, '"@type": "EducationalOrganization"')
        self.assertContains(home_resp, 'pwaInstallBtn')

        self.client.post(reverse('set_language'), {'language': 'te', 'next': '/courses/'}, follow=True)
        te_cat = self.client.get('/courses/')
        self.assertIn('కోర్సులను చూడండి', te_cat.content.decode('utf-8'))


class GoogleSearchSeoAndBrandingTests(TestCase):
    def setUp(self):
        from courses.models import CourseCategory, Course
        self.category = CourseCategory.objects.create(name='AI & ML', slug='ai-ml')
        self.trainer = CustomUser.objects.create_user(
            email='seo.trainer@example.com',
            username='seo_trainer',
            password='Password123!',
            role=CustomUser.Role.TRAINER,
            first_name='Chilukur',
            last_name='Vishnu Nandan',
        )
        self.student = CustomUser.objects.create_user(
            email='seo.student@example.com',
            username='seo_student',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
        )
        self.course = Course.objects.create(
            title='Python Programming',
            slug='python-programming',
            category=self.category,
            trainer=self.trainer,
            tagline='Foundations of Python backend and AI engineering',
            description='Learn Python syntax, functions, OOP, and APIs.',
            is_published=True,
        )

    def test_public_pages_metadata_headings_and_structured_data(self):
        home = self.client.get('/')
        self.assertEqual(home.status_code, 200)
        home_html = home.content.decode('utf-8')
        self.assertIn('<link rel="manifest" href="/manifest.json">', home_html)
        self.assertIn('<link rel="canonical" href="http://testserver/">', home_html)
        self.assertIn('"@type": "WebSite"', home_html)
        self.assertIn('"@type": "EducationalOrganization"', home_html)
        self.assertIn('"@type": "Person"', home_html)
        self.assertIn('SkillCraftAIHub', home_html)
        self.assertIn('Learn. Build. Grow.', home_html)

        trainer_page = self.client.get('/about-trainer/')
        self.assertEqual(trainer_page.status_code, 200)
        trainer_html = trainer_page.content.decode('utf-8')
        self.assertIn('C. Vishnu Nandan – Trainer &amp; CEO of SkillCraftAIHub', trainer_html)
        self.assertIn('<h1 class="display-5 fw-extrabold text-white mb-2">C. Vishnu Nandan | Trainer and CEO</h1>', trainer_html)
        self.assertIn('#person-trainer', trainer_html)
        self.assertIn('#organization', trainer_html)
        self.assertIn('"@type": "BreadcrumbList"', trainer_html)

        about_page = self.client.get('/about/')
        self.assertEqual(about_page.status_code, 200)
        about_html = about_page.content.decode('utf-8')
        self.assertIn('About SkillCraftAIHub | Technical Training Institute in Ballari', about_html)
        self.assertIn('About SkillCraftAIHub – Learn. Build. Grow.', about_html)
        self.assertIn('Upcoming in Ballari', about_html)

        contact_page = self.client.get('/contact/')
        self.assertEqual(contact_page.status_code, 200)
        self.assertIn('Upcoming in Ballari', contact_page.content.decode('utf-8'))

        course_page = self.client.get(f'/courses/{self.course.slug}/')
        self.assertEqual(course_page.status_code, 200)
        course_html = course_page.content.decode('utf-8')
        self.assertIn('"@type": "Course"', course_html)
        self.assertNotIn('"@type": "AggregateRating"', course_html)
        self.assertIn('<link rel="canonical" href="http://testserver/courses/python-programming/">', course_html)

        filtered = self.client.get('/courses/?q=Python')
        self.assertEqual(filtered.status_code, 200)
        filtered_html = filtered.content.decode('utf-8')
        self.assertIn('<link rel="canonical" href="http://testserver/courses/">', filtered_html)
        self.assertIn('<meta name="robots" content="noindex, follow">', filtered_html)

    def test_blog_seed_articles_and_author_verification(self):
        from django.core.management import call_command
        from core.models import BlogPost

        call_command('seed_blog_articles')
        self.assertEqual(BlogPost.objects.filter(is_published=True).count(), 12)

        blog_list = self.client.get('/blog/')
        self.assertEqual(blog_list.status_code, 200)
        self.assertIn('Introduction to Python Programming', blog_list.content.decode('utf-8'))

        post = BlogPost.objects.get(slug='introduction-to-python-programming')
        detail_unverified = self.client.get(f'/blog/{post.slug}/').content.decode('utf-8')
        self.assertIn('"@type": "BlogPosting"', detail_unverified)
        self.assertIn('SkillCraftAIHub Editorial Team', detail_unverified)

        post.is_author_verified = True
        post.save(update_fields=['is_author_verified'])
        detail_verified = self.client.get(f'/blog/{post.slug}/').content.decode('utf-8')
        self.assertIn('C. Vishnu Nandan', detail_verified)

        sitemap = self.client.get('/sitemap.xml').content.decode('utf-8')
        self.assertIn(f'/blog/{post.slug}/', sitemap)
        self.assertIn('/courses/python-programming/', sitemap)
        self.assertNotIn('/accounts/', sitemap)
        self.assertNotIn('/dashboard/', sitemap)

    def test_robots_private_noindex_and_404(self):
        robots = self.client.get('/robots.txt')
        self.assertEqual(robots.status_code, 200)
        robots_txt = robots.content.decode('utf-8')
        for blocked in ('Disallow: /admin/', 'Disallow: /accounts/', 'Disallow: /dashboard/', 'Disallow: /payments/', 'Disallow: /videos/', 'Disallow: /api/'):
            self.assertIn(blocked, robots_txt)
        self.assertIn('Allow: /static/', robots_txt)

        for route in ('/accounts/login/', '/accounts/register/', '/accounts/trainer-login/'):
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200)
            self.assertIn('<meta name="robots" content="noindex, nofollow">', resp.content.decode('utf-8'))

        self.client.force_login(self.student)
        dash = self.client.get('/accounts/student/dashboard/')
        self.assertEqual(dash.status_code, 200)
        self.assertIn('<meta name="robots" content="noindex, nofollow">', dash.content.decode('utf-8'))

        not_found = self.client.get('/nonexistent-seo-check-page/')
        self.assertEqual(not_found.status_code, 404)
        self.assertIn('<meta name="robots" content="noindex, nofollow">', not_found.content.decode('utf-8'))


class RenderProductionReadinessTests(TestCase):
    def test_parse_json_env_handles_quotes_and_escaped_newlines(self):
        from core.ai_client import parse_json_env

        quoted = '\'{"type": "service_account", "private_key": "line1\\\\nline2"}\''
        parsed = parse_json_env(quoted, 'TEST_JSON')
        self.assertEqual(parsed.get('type'), 'service_account')
        self.assertEqual(parsed.get('private_key'), 'line1\nline2')
        self.assertEqual(parse_json_env('not-json', 'BAD'), {})

    def test_gemini_client_detects_aq_vertex_express_key(self):
        from django.test import override_settings
        from core.ai_client import get_gemini_client

        with override_settings(GEMINI_API_KEY='AQ.TestVertexExpressKey'), patch('google.genai.Client') as mock_client:
            get_gemini_client()
            mock_client.assert_called_once_with(api_key='AQ.TestVertexExpressKey', vertexai=True)

        with override_settings(GEMINI_API_KEY='AIzaTestDeveloperKey'), patch('google.genai.Client') as mock_client:
            get_gemini_client()
            mock_client.assert_called_once_with(api_key='AIzaTestDeveloperKey')

    def test_welcome_email_uses_site_url_instead_of_localhost(self):
        from django.test import override_settings
        from accounts.email_utils import send_candidate_welcome_email

        with override_settings(SITE_URL='https://skillcraftaihub.onrender.com'):
            with patch('accounts.email_utils.send_email_detailed', return_value={'sent': True, 'message_id': 'm1', 'error': ''}) as mock_send:
                ok = send_candidate_welcome_email(to_email='prod@example.com', recipient_name='Prod Student')
                self.assertTrue(ok)
                sent_html = mock_send.call_args.args[2]
                self.assertIn('https://skillcraftaihub.onrender.com/accounts/student/dashboard/', sent_html)
                self.assertNotIn('127.0.0.1:8000', sent_html)

    def test_password_reset_handles_email_backend_error_gracefully(self):
        CustomUser.objects.create_user(
            email='reset.user@example.com',
            username='reset_user',
            password='Password123!',
        )
        with patch('django.contrib.auth.forms.PasswordResetForm.save', side_effect=RuntimeError('SMTP unreachable')):
            resp = self.client.post(reverse('accounts:password_reset'), {'email': 'reset.user@example.com'})
            self.assertEqual(resp.status_code, 200)
            self.assertIn('Unable to dispatch the password reset email right now', resp.content.decode('utf-8'))

    def test_media_route_serves_existing_file_even_when_debug_false(self):
        from pathlib import Path
        from django.conf import settings as dj_settings

        media_dir = Path(dj_settings.MEDIA_ROOT) / 'test_prod_media'
        media_dir.mkdir(parents=True, exist_ok=True)
        sample_file = media_dir / 'hello.txt'
        sample_file.write_text('render-media-ok', encoding='utf-8')
        try:
            resp = self.client.get('/media/test_prod_media/hello.txt')
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(b''.join(resp.streaming_content), b'render-media-ok')
        finally:
            sample_file.unlink(missing_ok=True)
            if media_dir.exists():
                media_dir.rmdir()

    def test_combo_default_handles_empty_db_without_404(self):
        from courses.models import ComboPackage
        ComboPackage.objects.all().delete()
        resp = self.client.get(reverse('courses:combo_default'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp['Location'], reverse('courses:list'))

    def test_checkout_combo_handles_empty_db_without_404(self):
        from courses.models import ComboPackage
        ComboPackage.objects.all().delete()
        user = CustomUser.objects.create_user(
            email='combo.empty@example.com',
            username='combo_empty',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
        )
        self.client.force_login(user)
        resp = self.client.get(reverse('payments:checkout_combo'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp['Location'], reverse('courses:list'))

    def test_scorm_asset_allows_sameorigin_iframe_framing(self):
        from pathlib import Path
        from django.conf import settings as dj_settings
        from courses.models import Course, CourseCategory
        from videos.models import InteractiveContentPackage

        cat = CourseCategory.objects.create(name='SCORM AI', slug='scorm-ai')
        trainer = CustomUser.objects.create_user(
            email='scorm.trainer@example.com',
            username='scorm_trainer',
            password='Password123!',
            role=CustomUser.Role.TRAINER,
        )
        course = Course.objects.create(
            title='SCORM Course',
            slug='scorm-course',
            category=cat,
            trainer=trainer,
            is_published=True,
        )
        prefix = 'scorm_packages/test_pkg_sameorigin'
        pkg_dir = Path(dj_settings.MEDIA_ROOT) / prefix
        pkg_dir.mkdir(parents=True, exist_ok=True)
        index_file = pkg_dir / 'index.html'
        index_file.write_text('<h1>SCORM Ready</h1>', encoding='utf-8')
        try:
            pkg = InteractiveContentPackage.objects.create(
                course=course,
                uploaded_by=trainer,
                title='Interactive Lab',
                extracted_storage_prefix=prefix,
                launch_file='index.html',
                is_published=True,
            )
            self.client.force_login(trainer)
            resp = self.client.get(
                reverse('videos:scorm_asset', kwargs={'package_id': pkg.id, 'asset_path': 'index.html'})
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers.get('X-Frame-Options'), 'SAMEORIGIN')
        finally:
            index_file.unlink(missing_ok=True)
            if pkg_dir.exists():
                pkg_dir.rmdir()

    def test_health_check_exempt_from_ssl_redirect(self):
        from django.test import override_settings

        with override_settings(
            SECURE_SSL_REDIRECT=True,
            SECURE_REDIRECT_EXEMPT=[r'^health/?$'],
            ALLOWED_HOSTS=['skillcraftaihub.onrender.com', 'testserver'],
        ):
            health_resp = self.client.get('/health/', HTTP_HOST='skillcraftaihub.onrender.com')
            self.assertEqual(health_resp.status_code, 200)
            home_resp = self.client.get('/', HTTP_HOST='skillcraftaihub.onrender.com')
            self.assertEqual(home_resp.status_code, 301)
