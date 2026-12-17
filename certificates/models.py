import secrets
import uuid
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.conf import settings
from django.urls import reverse


class Certificate(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        REVOKED = 'REVOKED', 'Revoked'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    certificate_code = models.CharField(max_length=64, unique=True, db_index=True)
    verification_token = models.CharField(max_length=64, unique=True, db_index=True, blank=True, default='')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='certificates')
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='certificates')
    issue_date = models.DateField(auto_now_add=True)
    pdf_file = models.FileField(upload_to='certificates/', blank=True, null=True)
    is_valid = models.BooleanField(default=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    assessment_status = models.CharField(max_length=20, default='COMPLETED')
    revoked_reason = models.TextField(blank=True, default='')
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='revoked_certificates',
    )
    reissue_of = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reissues',
    )
    reissue_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-issue_date']
        constraints = [
            models.UniqueConstraint(
                fields=('user', 'course'),
                condition=models.Q(status='ACTIVE'),
                name='unique_active_certificate_per_student_course',
            ),
        ]

    def __str__(self):
        return f"Certificate {self.certificate_code}: {self.user.get_full_name() or self.user.email} - {self.course.title}"

    def save(self, *args, **kwargs):
        if not self.verification_token:
            self.verification_token = secrets.token_urlsafe(32)
        super().save(*args, **kwargs)

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE and self.is_valid

    def get_absolute_url(self):
        return reverse('certificates:verify', kwargs={'code': self.verification_token})


class CertificateRequirement(models.Model):
    course = models.OneToOneField(
        'courses.Course',
        on_delete=models.CASCADE,
        related_name='certificate_requirement',
    )
    is_enabled = models.BooleanField(default=True)
    required_lesson_completion_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('100.00'),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    require_mandatory_assignments = models.BooleanField(default=True)
    minimum_quiz_score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('60.00'),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    require_final_assessment = models.BooleanField(default=True)
    require_final_project_approval = models.BooleanField(default=False)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='certificate_requirement_updates',
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Certificate requirements: {self.course.title}"


class CertificateAuditLog(models.Model):
    class Action(models.TextChoices):
        ISSUED = 'ISSUED', 'Issued'
        REVOKED = 'REVOKED', 'Revoked'
        REISSUED = 'REISSUED', 'Reissued'

    certificate = models.ForeignKey(
        Certificate,
        on_delete=models.CASCADE,
        related_name='audit_logs',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='certificate_audit_actions',
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    reason = models.TextField(blank=True, default='')
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.get_action_display()}: {self.certificate.certificate_code}"
