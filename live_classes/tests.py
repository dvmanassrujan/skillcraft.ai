from datetime import date, time, timedelta
from decimal import Decimal
from django.core import mail
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from accounts.models import CustomUser
from courses.models import CourseCategory, Course
from enrollments.models import Enrollment
from .models import LiveClass, LiveClassAttendance, DemoSession, DemoBooking


class LiveClassesTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.trainer = CustomUser.objects.create_user(
            email='trainer_live@example.com',
            username='trainer_live',
            password='Password123!',
            role=CustomUser.Role.TRAINER
        )
        self.student = CustomUser.objects.create_user(
            email='student_live@example.com',
            username='student_live',
            password='Password123!',
            role=CustomUser.Role.STUDENT
        )
        self.category = CourseCategory.objects.create(name='AI Engineering')
        self.course = Course.objects.create(
            title='Agentic AI Swarms',
            category=self.category,
            trainer=self.trainer,
            price=Decimal('5000.00'),
            is_published=True
        )

    def test_trainer_schedule_live_class(self):
        self.client.force_login(self.trainer)
        future_time = timezone.now() + timedelta(days=2)
        resp = self.client.post(reverse('live_classes:schedule'), {
            'course': self.course.id,
            'title': 'LangGraph Multi-Agent Office Hours',
            'description': 'Live debugging of autonomous research agent graph.',
            'scheduled_start_time': future_time.strftime('%Y-%m-%dT%H:%M'),
            'duration_minutes': 60,
            'meeting_link': 'https://meet.google.com/abc-defg-hij',
            'status': LiveClass.Status.UPCOMING
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(LiveClass.objects.filter(title='LangGraph Multi-Agent Office Hours').exists())

    def test_student_join_requires_enrollment(self):
        cls = LiveClass.objects.create(
            course=self.course,
            trainer=self.trainer,
            title='Weekly Live Mentorship',
            scheduled_start_time=timezone.now() + timedelta(hours=1),
            meeting_link='https://meet.google.com/test-room'
        )

        # Unenrolled student attempt to join should be denied and redirected
        self.client.force_login(self.student)
        resp = self.client.get(reverse('live_classes:join', kwargs={'class_id': cls.id}))
        self.assertEqual(resp.status_code, 302)
        self.assertRedirects(resp, reverse('courses:detail', kwargs={'slug': self.course.slug}))

        # Enrolled student can join (and initial attendance record is created)
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        resp_enrolled = self.client.get(reverse('live_classes:join', kwargs={'class_id': cls.id}))
        self.assertEqual(resp_enrolled.status_code, 302)
        self.assertEqual(resp_enrolled.url, 'https://meet.google.com/test-room')
        att = LiveClassAttendance.objects.get(live_class=cls, student=self.student)
        self.assertEqual(att.status, LiveClassAttendance.AttendanceStatus.PRESENT)
        self.assertIsNotNone(att.joined_at)

    def test_trainer_bulk_mark_attendance_and_reports_with_rbac(self):
        student2 = CustomUser.objects.create_user(
            email='student2_live@example.com',
            username='student2_live',
            password='Password123!',
            role=CustomUser.Role.STUDENT,
        )
        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        Enrollment.objects.create(user=student2, course=self.course, is_active=True)

        cls1 = LiveClass.objects.create(
            course=self.course,
            trainer=self.trainer,
            title='Session 1: Python Decorators',
            scheduled_start_time=timezone.now() - timedelta(days=1),
            meeting_link='https://meet.google.com/s1',
            status=LiveClass.Status.COMPLETED,
        )
        cls2 = LiveClass.objects.create(
            course=self.course,
            trainer=self.trainer,
            title='Session 2: AsyncIO Patterns',
            scheduled_start_time=timezone.now() - timedelta(hours=4),
            meeting_link='https://meet.google.com/s2',
            status=LiveClass.Status.COMPLETED,
        )

        # Student cannot access trainer attendance marking endpoint
        self.client.force_login(self.student)
        self.assertNotEqual(
            self.client.get(reverse('live_classes:mark_attendance', kwargs={'class_id': cls1.id})).status_code,
            200,
        )

        # Trainer marks Session 1 (student PRESENT, student2 ABSENT) & Session 2 (student ABSENT, student2 LATE)
        self.client.force_login(self.trainer)
        self.client.post(reverse('live_classes:mark_attendance', kwargs={'class_id': cls1.id}), {
            f'status_{self.student.id}': 'PRESENT',
            f'remarks_{self.student.id}': 'Active participation',
            f'status_{student2.id}': 'ABSENT',
            f'remarks_{student2.id}': 'Missed live class',
        })
        self.client.post(reverse('live_classes:mark_attendance', kwargs={'class_id': cls2.id}), {
            f'status_{self.student.id}': 'ABSENT',
            f'status_{student2.id}': 'LATE',
        })

        trainer_report = self.client.get(reverse('live_classes:attendance_report'))
        self.assertEqual(trainer_report.status_code, 200)
        self.assertEqual(len(trainer_report.context['session_reports']), 2)

        # Student 1 checks own report: 1 attended, 1 missed -> 50.0%
        self.client.force_login(self.student)
        stu_report = self.client.get(reverse('live_classes:attendance_report'))
        self.assertEqual(stu_report.status_code, 200)
        self.assertEqual(stu_report.context['summary']['attended_count'], 1)
        self.assertEqual(stu_report.context['summary']['missed_count'], 1)
        self.assertEqual(stu_report.context['summary']['attendance_pct'], 50.0)

    def test_free_demo_booking_duplicate_conflict_and_trainer_approval(self):
        # Trainer creates an open demo slot
        self.client.force_login(self.trainer)
        slot_date = (timezone.localdate() + timedelta(days=3)).isoformat()
        self.client.post(reverse('live_classes:manage_demos'), {
            'action': 'create_slot',
            'course_id': self.course.id,
            'title': 'Agentic AI Career Orientation',
            'session_date': slot_date,
            'start_time': '18:00',
            'duration_minutes': 45,
            'max_seats': 10,
            'meeting_link': 'https://meet.google.com/demo-open',
        })
        ds = DemoSession.objects.get(title='Agentic AI Career Orientation')

        # Public visitor books demo (unauthenticated)
        self.client.logout()
        mail.outbox = []
        custom_date = (timezone.localdate() + timedelta(days=5)).isoformat()
        resp = self.client.post(reverse('live_classes:book_demo'), {
            'course_id': self.course.id,
            'preferred_date': custom_date,
            'preferred_time': '19:00',
            'visitor_name': 'Ravi Kumar',
            'visitor_email': 'ravi.demo@example.com',
            'visitor_phone': '+91 9876543211',
            'notes': 'Want to see syllabus and live project structure.',
        })
        self.assertEqual(resp.status_code, 200)
        booking = DemoBooking.objects.get(visitor_email='ravi.demo@example.com')
        self.assertTrue(booking.booking_code.startswith('DEMO-'))
        self.assertTrue(booking.confirmation_email_sent)
        self.assertEqual(len(mail.outbox), 1)

        # Duplicate booking for same email & course blocked
        self.client.post(reverse('live_classes:book_demo'), {
            'course_id': self.course.id,
            'preferred_date': custom_date,
            'preferred_time': '20:00',
            'visitor_name': 'Ravi Kumar',
            'visitor_email': 'ravi.demo@example.com',
            'visitor_phone': '+91 9876543211',
        })
        self.assertEqual(DemoBooking.objects.filter(visitor_email='ravi.demo@example.com').count(), 1)

        # Time-slot conflict for different visitor blocked on custom slot
        self.client.post(reverse('live_classes:book_demo'), {
            'course_id': self.course.id,
            'preferred_date': custom_date,
            'preferred_time': '19:00',
            'visitor_name': 'Another Visitor',
            'visitor_email': 'other.demo@example.com',
            'visitor_phone': '+91 9000000000',
        })
        self.assertFalse(DemoBooking.objects.filter(visitor_email='other.demo@example.com').exists())

        # Valid slot booking on pre-created DemoSession succeeds
        self.client.post(reverse('live_classes:book_demo'), {
            'demo_session_id': ds.id,
            'visitor_name': 'Sneha M',
            'visitor_email': 'sneha.demo@example.com',
            'visitor_phone': '+91 9111111111',
        })
        self.assertEqual(ds.booked_seats, 1)

        # Trainer approves Ravi's booking
        self.client.force_login(self.trainer)
        self.client.post(reverse('live_classes:manage_demos'), {
            'action': 'update_booking',
            'booking_id': booking.id,
            'status': DemoBooking.Status.APPROVED,
            'trainer_notes': 'Looking forward to meeting you!',
        })
        booking.refresh_from_db()
        self.assertEqual(booking.status, DemoBooking.Status.APPROVED)

    def test_live_class_conflict_reschedule_and_provider_webhook(self):
        from live_classes.models import LiveClassProviderConfig, LiveClassAttendance

        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        LiveClassProviderConfig.objects.create(
            provider=LiveClass.Provider.ZOOM,
            is_enabled=True,
            client_id='zoom_client_01',
        )
        t1 = timezone.now() + timedelta(days=2, hours=2)
        c1 = LiveClass.objects.create(
            course=self.course,
            trainer=self.trainer,
            provider=LiveClass.Provider.ZOOM,
            external_meeting_id='ZOOM-9988',
            title='Zoom ML Session 1',
            scheduled_start_time=t1,
            duration_minutes=60,
            meeting_link='https://zoom.us/j/9988',
        )

        # Overlapping live class by same trainer blocked cleanly
        self.client.force_login(self.trainer)
        resp_conflict = self.client.post(reverse('live_classes:schedule'), {
            'course': self.course.id,
            'provider': LiveClass.Provider.ZOOM,
            'title': 'Conflicting Session',
            'scheduled_start_time': timezone.localtime(t1 + timedelta(minutes=30)).strftime('%Y-%m-%dT%H:%M'),
            'duration_minutes': 60,
            'meeting_link': 'https://zoom.us/j/9999',
            'status': LiveClass.Status.UPCOMING,
        })
        self.assertEqual(resp_conflict.status_code, 200)
        self.assertFalse(LiveClass.objects.filter(title='Conflicting Session').exists())

        # Reschedule to non-overlapping slot succeeds & logs history
        new_t = t1 + timedelta(hours=3)
        self.client.post(reverse('live_classes:reschedule', kwargs={'class_id': c1.id}), {
            'scheduled_start_time': timezone.localtime(new_t).strftime('%Y-%m-%dT%H:%M'),
            'meeting_link': 'https://zoom.us/j/9988-new',
        })
        c1.refresh_from_db()
        self.assertEqual(c1.status, LiveClass.Status.RESCHEDULED)
        self.assertEqual(c1.reschedule_count, 1)

        # Webhook marks verified enrolled participant as PRESENT
        import json
        self.client.logout()
        wh_resp = self.client.post(
            reverse('live_classes:provider_webhook', kwargs={'provider': 'zoom'}),
            data=json.dumps({
                'external_meeting_id': 'ZOOM-9988',
                'event': 'participant.joined',
                'participant_email': self.student.email,
            }),
            content_type='application/json',
        )
        self.assertEqual(wh_resp.status_code, 200)
        self.assertTrue(
            LiveClassAttendance.objects.filter(
                live_class=c1, student=self.student, status=LiveClassAttendance.AttendanceStatus.PRESENT
            ).exists()
        )

    def test_ics_calendar_export_and_reminder_deduplication(self):
        from django.core import mail
        from live_classes.models import ClassReminderDispatch

        Enrollment.objects.create(user=self.student, course=self.course, is_active=True)
        lc = LiveClass.objects.create(
            course=self.course,
            trainer=self.trainer,
            title='Timezone Sync Workshop',
            scheduled_start_time=timezone.now() + timedelta(days=1),
            duration_minutes=60,
            meeting_link='https://meet.google.com/tz-sync-01',
        )

        # Student exports .ics calendar feed
        self.client.force_login(self.student)
        ics_resp = self.client.get(reverse('live_classes:ics_feed'))
        self.assertEqual(ics_resp.status_code, 200)
        self.assertIn('text/calendar', ics_resp['Content-Type'])
        body = ics_resp.content.decode('utf-8')
        self.assertIn('BEGIN:VCALENDAR', body)
        self.assertIn('Timezone Sync Workshop', body)
        self.assertIn('TRIGGER:-PT30M', body)

        # Sending same reminder window twice skips duplicate dispatch cleanly
        self.client.force_login(self.trainer)
        mail.outbox = []
        self.client.post(reverse('live_classes:remind', kwargs={'class_id': lc.id}), {'reminder_window_minutes': '30'})
        first_mails = len(mail.outbox)
        self.client.post(reverse('live_classes:remind', kwargs={'class_id': lc.id}), {'reminder_window_minutes': '30'})
        self.assertEqual(len(mail.outbox), first_mails)
        self.assertEqual(ClassReminderDispatch.objects.filter(live_class=lc, student=self.student, reminder_window_minutes=30).count(), 1)
