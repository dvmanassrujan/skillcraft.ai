import csv
import io
import json
import secrets
from datetime import timedelta
from django.utils import timezone
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from accounts.models import DataExportAudit, StudentProfile, StudentPortfolio
from enrollments.models import Enrollment
from progress.models import CourseProgress, LessonProgress, StudentCompetencyRecord
from assessments.models import AssignmentSubmission, QuizAttempt, CodingAssessmentAttempt
from live_classes.models import LiveClassAttendance
from certificates.models import Certificate
from videos.models import InteractiveAttemptTracking


class LearningDataExportService:
    """Builds self-only privacy-safe learning data exports in JSON, CSV, and PDF."""

    @classmethod
    def collect_student_payload(cls, user) -> dict:
        profile = StudentProfile.objects.filter(user=user).first()
        portfolio = StudentPortfolio.objects.filter(student=user).first()

        enrollments = [
            {
                'course': e.course.title,
                'type': e.get_enrollment_type_display(),
                'is_active': e.is_active,
                'enrolled_at': timezone.localtime(e.enrolled_at).isoformat(),
            }
            for e in Enrollment.objects.filter(user=user).select_related('course')
        ]

        progresses = [
            {
                'course': cp.course.title,
                'completed_lessons': cp.completed_lessons_count,
                'total_lessons': cp.total_lessons_count,
                'completion_percentage': float(cp.completion_percentage),
                'is_completed': cp.is_completed,
            }
            for cp in CourseProgress.objects.filter(user=user).select_related('course')
        ]

        completed_lessons = [
            {
                'course': lp.lesson.module.course.title,
                'lesson': lp.lesson.title,
                'watched_seconds': lp.watched_duration_seconds,
                'completed_at': timezone.localtime(lp.completed_at).isoformat() if lp.completed_at else None,
            }
            for lp in LessonProgress.objects.filter(user=user, is_completed=True).select_related('lesson__module__course')
        ]

        assignments = [
            {
                'course': sub.assignment.course.title,
                'assignment': sub.assignment.title,
                'marks_obtained': sub.marks_obtained,
                'max_marks': sub.assignment.max_marks,
                'is_graded': sub.is_graded,
                'submitted_at': timezone.localtime(sub.submitted_at).isoformat(),
            }
            for sub in AssignmentSubmission.objects.filter(student=user).select_related('assignment__course')
        ]

        quizzes = [
            {
                'course': qa.quiz.course.title,
                'quiz': qa.quiz.title,
                'score': qa.score,
                'total_marks': qa.total_marks,
                'percentage': float(qa.percentage),
                'passed': qa.passed,
                'attempted_at': timezone.localtime(qa.attempted_at).isoformat(),
            }
            for qa in QuizAttempt.objects.filter(student=user).select_related('quiz__course')
        ]

        coding = [
            {
                'course': ca.assessment.course.title,
                'assessment': ca.assessment.title,
                'score': ca.score,
                'total_marks': ca.total_marks,
                'percentage': float(ca.percentage),
                'passed': ca.passed,
            }
            for ca in CodingAssessmentAttempt.objects.filter(student=user, is_submitted=True).select_related('assessment__course')
        ]

        attendance = [
            {
                'course': att.live_class.course.title,
                'session': att.live_class.title,
                'status': att.status,
                'scheduled_at': timezone.localtime(att.live_class.scheduled_start_time).isoformat(),
            }
            for att in LiveClassAttendance.objects.filter(student=user).select_related('live_class__course')
        ]

        certificates = [
            {
                'course': c.course.title,
                'certificate_code': c.certificate_code,
                'issue_date': c.issue_date.isoformat(),
                'is_valid': c.is_valid,
            }
            for c in Certificate.objects.filter(user=user).select_related('course')
        ]

        competencies = [
            {
                'course': r.competency.course.title,
                'competency': r.competency.title,
                'status': r.proficiency_status,
                'evidence_score': float(r.evidence_score),
                'trainer_verified': r.trainer_verified,
            }
            for r in StudentCompetencyRecord.objects.filter(student=user).select_related('competency__course')
        ]

        interactive = [
            {
                'course': it.package.course.title,
                'package': it.package.title,
                'attempt_number': it.attempt_number,
                'status': it.cmi_status,
                'score_raw': float(it.score_raw) if it.score_raw is not None else None,
                'total_time_seconds': it.total_time_seconds,
            }
            for it in InteractiveAttemptTracking.objects.filter(student=user).select_related('package__course')
        ]

        return {
            'exported_at': timezone.now().isoformat(),
            'student_profile': {
                'email': user.email,
                'full_name': user.get_full_name() or user.username,
                'timezone': getattr(user, 'timezone', 'Asia/Kolkata'),
                'headline': profile.headline if profile else '',
                'education': profile.education if profile else '',
                'target_job_role': profile.target_job_role if profile else '',
                'github_url': profile.github_url if profile else '',
                'linkedin_url': profile.linkedin_url if profile else '',
            },
            'portfolio': {
                'slug': portfolio.slug if portfolio else '',
                'visibility': portfolio.visibility if portfolio else '',
                'skills': portfolio.skills if portfolio else '',
            },
            'enrollments': enrollments,
            'course_progress': progresses,
            'completed_lessons': completed_lessons,
            'assignments': assignments,
            'quizzes': quizzes,
            'coding_assessments': coding,
            'attendance': attendance,
            'certificates': certificates,
            'competencies': competencies,
            'interactive_scorm_h5p': interactive,
        }

    @classmethod
    def render_json(cls, payload: dict) -> bytes:
        return json.dumps(payload, indent=2, default=str).encode('utf-8')

    @classmethod
    def render_csv(cls, payload: dict) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(['Section', 'Item / Course', 'Detail 1', 'Detail 2', 'Timestamp / Status'])

        sp = payload['student_profile']
        writer.writerow(['Profile', sp['full_name'], sp['email'], sp['timezone'], sp['education']])

        for e in payload['enrollments']:
            writer.writerow(['Enrollment', e['course'], e['type'], f"Active={e['is_active']}", e['enrolled_at']])
        for p in payload['course_progress']:
            writer.writerow(['CourseProgress', p['course'], f"{p['completed_lessons']}/{p['total_lessons']} lessons", f"{p['completion_percentage']}%", f"Completed={p['is_completed']}"])
        for a in payload['assignments']:
            writer.writerow(['Assignment', a['course'], a['assignment'], f"{a['marks_obtained']}/{a['max_marks']}", a['submitted_at']])
        for q in payload['quizzes']:
            writer.writerow(['Quiz', q['course'], q['quiz'], f"{q['percentage']}%", f"Passed={q['passed']}"])
        for att in payload['attendance']:
            writer.writerow(['Attendance', att['course'], att['session'], att['status'], att['scheduled_at']])
        for cert in payload['certificates']:
            writer.writerow(['Certificate', cert['course'], cert['certificate_code'], f"Valid={cert['is_valid']}", cert['issue_date']])
        for comp in payload['competencies']:
            writer.writerow(['Competency', comp['course'], comp['competency'], f"{comp['evidence_score']}%", comp['status']])

        return buf.getvalue().encode('utf-8')

    @classmethod
    def render_pdf(cls, payload: dict) -> bytes:
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=letter)
        width, height = letter
        y = height - 45

        def write_line(text, font='Helvetica', size=10, step=15):
            nonlocal y
            if y < 50:
                c.showPage()
                y = height - 45
            c.setFont(font, size)
            c.drawString(45, y, str(text)[:98])
            y -= step

        sp = payload['student_profile']
        write_line("SkillCraft.AI — Student Learning Transcript & Data Export", 'Helvetica-Bold', 14, 22)
        write_line(f"Student: {sp['full_name']} ({sp['email']}) | Timezone: {sp['timezone']}", 'Helvetica', 10, 18)

        write_line("Enrolled Courses & Progress:", 'Helvetica-Bold', 11, 16)
        if not payload['course_progress']:
            write_line("  No course progress recorded yet.", 'Helvetica', 9, 14)
        for p in payload['course_progress']:
            write_line(f"  • {p['course']}: {p['completion_percentage']}% ({p['completed_lessons']}/{p['total_lessons']} lessons)", 'Helvetica', 9, 14)

        write_line("Assessments & Assignments:", 'Helvetica-Bold', 11, 16)
        for a in payload['assignments']:
            write_line(f"  • Assignment [{a['course']}]: {a['assignment']} — Marks: {a['marks_obtained']}/{a['max_marks']}", 'Helvetica', 9, 14)
        for q in payload['quizzes']:
            write_line(f"  • Quiz [{q['course']}]: {q['quiz']} — {q['percentage']}% (Passed={q['passed']})", 'Helvetica', 9, 14)

        write_line("Certificates & Competencies:", 'Helvetica-Bold', 11, 16)
        for cert in payload['certificates']:
            write_line(f"  • Certificate {cert['certificate_code']} ({cert['course']}) — Issued {cert['issue_date']}", 'Helvetica', 9, 14)
        for comp in payload['competencies']:
            write_line(f"  • Competency [{comp['course']}]: {comp['competency']} — {comp['status']} ({comp['evidence_score']}%)", 'Helvetica', 9, 14)

        c.save()
        return buf.getvalue()

    @classmethod
    def create_export_record(cls, user, export_format: str, ttl_minutes: int = 15, ip_address=None) -> DataExportAudit:
        token = secrets.token_urlsafe(32)
        return DataExportAudit.objects.create(
            student=user,
            export_format=export_format,
            download_token=token,
            expires_at=timezone.now() + timedelta(minutes=ttl_minutes),
            ip_address=ip_address,
        )
