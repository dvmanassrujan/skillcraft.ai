import secrets
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from assessments.models import (
    AssignmentSubmission,
    CodingAssessmentAttempt,
    QuizAttempt,
    StudentProjectSubmission,
)
from courses.models import Course
from enrollments.models import Enrollment
from progress.models import CourseProgress

from .models import (
    Certificate,
    CertificateAuditLog,
    CertificateRequirement,
)


class CertificateEligibilityError(Exception):
    pass


class CertificateDuplicateError(CertificateEligibilityError):
    pass


@dataclass
class CertificateEligibilityResult:
    eligible: bool
    reasons: list[str]
    snapshot: dict


class CertificateEligibilityService:
    @classmethod
    def evaluate(cls, user, course) -> CertificateEligibilityResult:
        requirement, _ = CertificateRequirement.objects.get_or_create(course=course)
        reasons = []

        enrollment_active = Enrollment.objects.filter(
            user=user,
            course=course,
            is_active=True,
        ).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())
        ).exists()
        if not enrollment_active:
            reasons.append("An active enrollment is required.")

        progress, _ = CourseProgress.objects.get_or_create(user=user, course=course)
        progress.recalculate()
        lesson_percentage = (
            Decimal(progress.completed_lessons_count) / Decimal(progress.total_lessons_count) * Decimal('100')
            if progress.total_lessons_count
            else Decimal('0')
        )
        if lesson_percentage < requirement.required_lesson_completion_percentage:
            reasons.append(
                f"Lesson completion must reach {requirement.required_lesson_completion_percentage}% "
                f"(current: {lesson_percentage.quantize(Decimal('0.01'))}%)."
            )

        assignments = course.assignments.all()
        assignment_ids = set(assignments.values_list('id', flat=True))
        graded_assignment_ids = set(
            AssignmentSubmission.objects.filter(
                student=user,
                assignment__course=course,
                is_graded=True,
            ).values_list('assignment_id', flat=True)
        )
        assignments_completed = assignment_ids.issubset(graded_assignment_ids)
        if requirement.require_mandatory_assignments and not assignments_completed:
            reasons.append("All mandatory assignments must be submitted and graded.")

        module_quizzes = course.quizzes.filter(module__isnull=False)
        module_quiz_ids = list(module_quizzes.values_list('id', flat=True))
        quiz_completed = all(
            QuizAttempt.objects.filter(
                student=user,
                quiz_id=quiz_id,
                passed=True,
                percentage__gte=requirement.minimum_quiz_score,
            ).exists()
            for quiz_id in module_quiz_ids
        )
        if module_quiz_ids and not quiz_completed:
            reasons.append(
                f"Every module quiz must meet the minimum score of {requirement.minimum_quiz_score}%."
            )

        final_assessment_status = 'NOT_REQUIRED'
        coding_assessments = course.coding_assessments.filter(is_published=True)
        if requirement.require_final_assessment:
            coding_ids = list(coding_assessments.values_list('id', flat=True))
            if coding_ids:
                final_assessment_completed = all(
                    CodingAssessmentAttempt.objects.filter(
                        student=user,
                        assessment_id=assessment_id,
                        passed=True,
                        percentage__gte=requirement.minimum_quiz_score,
                    ).exists()
                    for assessment_id in coding_ids
                )
            else:
                final_quiz = course.quizzes.filter(module__isnull=True).order_by('id').first()
                final_assessment_completed = bool(final_quiz) and QuizAttempt.objects.filter(
                    student=user,
                    quiz=final_quiz,
                    passed=True,
                    percentage__gte=requirement.minimum_quiz_score,
                ).exists()
            final_assessment_status = 'COMPLETED' if final_assessment_completed else 'PENDING'
            if not final_assessment_completed:
                reasons.append("The final assessment has not been passed.")

        final_project_status = 'NOT_REQUIRED'
        if requirement.require_final_project_approval:
            final_projects = course.practical_projects.filter(
                level='FINAL',
            )
            final_project_ids = list(final_projects.values_list('id', flat=True))
            final_project_completed = bool(final_project_ids) and all(
                StudentProjectSubmission.objects.filter(
                    student=user,
                    project_id=project_id,
                    status=StudentProjectSubmission.Status.APPROVED,
                ).exists()
                for project_id in final_project_ids
            )
            final_project_status = 'COMPLETED' if final_project_completed else 'PENDING'
            if not final_project_completed:
                reasons.append("The final project must be approved.")

        if not requirement.is_enabled:
            reasons.append("Certificate generation is disabled for this course.")

        snapshot = {
            'enrollment_active': enrollment_active,
            'lesson_completion_percentage': str(lesson_percentage.quantize(Decimal('0.01'))),
            'required_lesson_completion_percentage': str(requirement.required_lesson_completion_percentage),
            'mandatory_assignments_completed': assignments_completed,
            'minimum_quiz_score': str(requirement.minimum_quiz_score),
            'module_quizzes_completed': quiz_completed,
            'final_assessment_status': final_assessment_status,
            'final_project_status': final_project_status,
            'course_duration_hours': course.duration_hours,
            'assessment_status': 'COMPLETED' if not reasons else 'PENDING',
        }
        return CertificateEligibilityResult(
            eligible=not reasons,
            reasons=reasons,
            snapshot=snapshot,
        )

    @staticmethod
    def _generate_certificate_code():
        while True:
            code = f"SCAI-{timezone.now():%Y}-{secrets.token_hex(6).upper()}"
            if not Certificate.objects.filter(certificate_code=code).exists():
                return code

    @classmethod
    def issue(cls, user, course, actor=None):
        with transaction.atomic():
            Course.objects.select_for_update().get(pk=course.pk)
            if Certificate.objects.select_for_update().filter(
                user=user,
                course=course,
                status=Certificate.Status.ACTIVE,
                is_valid=True,
            ).exists():
                raise CertificateDuplicateError("An active certificate already exists for this student and course.")

            result = cls.evaluate(user, course)
            if not result.eligible:
                raise CertificateEligibilityError(" ".join(result.reasons))

            certificate = Certificate.objects.create(
                certificate_code=cls._generate_certificate_code(),
                user=user,
                course=course,
                status=Certificate.Status.ACTIVE,
                is_valid=True,
                assessment_status='COMPLETED',
            )
            CertificateAuditLog.objects.create(
                certificate=certificate,
                actor=actor or user,
                action=CertificateAuditLog.Action.ISSUED,
                metadata=result.snapshot,
            )
            return certificate

    @classmethod
    def revoke(cls, certificate, actor, reason):
        if not reason.strip():
            raise CertificateEligibilityError("A revocation reason is required.")

        with transaction.atomic():
            certificate = Certificate.objects.select_for_update().get(pk=certificate.pk)
            if certificate.status == Certificate.Status.REVOKED:
                raise CertificateEligibilityError("This certificate is already revoked.")

            certificate.status = Certificate.Status.REVOKED
            certificate.is_valid = False
            certificate.revoked_reason = reason.strip()
            certificate.revoked_at = timezone.now()
            certificate.revoked_by = actor
            certificate.save(update_fields=[
                'status',
                'is_valid',
                'revoked_reason',
                'revoked_at',
                'revoked_by',
            ])
            CertificateAuditLog.objects.create(
                certificate=certificate,
                actor=actor,
                action=CertificateAuditLog.Action.REVOKED,
                reason=reason.strip(),
            )
            return certificate

    @classmethod
    def reissue(cls, certificate, actor, reason):
        if not reason.strip():
            raise CertificateEligibilityError("A reissue reason is required.")

        with transaction.atomic():
            old_certificate = Certificate.objects.select_for_update().get(pk=certificate.pk)
            result = cls.evaluate(old_certificate.user, old_certificate.course)
            if not result.eligible:
                raise CertificateEligibilityError(" ".join(result.reasons))

            if old_certificate.status == Certificate.Status.ACTIVE:
                cls.revoke(
                    old_certificate,
                    actor=actor,
                    reason=f"Reissued: {reason.strip()}",
                )

            new_certificate = Certificate.objects.create(
                certificate_code=cls._generate_certificate_code(),
                user=old_certificate.user,
                course=old_certificate.course,
                status=Certificate.Status.ACTIVE,
                is_valid=True,
                assessment_status='COMPLETED',
                reissue_of=old_certificate,
                reissue_count=old_certificate.reissue_count + 1,
            )
            CertificateAuditLog.objects.create(
                certificate=new_certificate,
                actor=actor,
                action=CertificateAuditLog.Action.REISSUED,
                reason=reason.strip(),
                metadata={
                    'reissued_from': old_certificate.certificate_code,
                    'eligibility': result.snapshot,
                },
            )
            return new_certificate
