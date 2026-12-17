import secrets
import uuid
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.utils.text import slugify
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver


class CustomUserManager(BaseUserManager):
    """Custom user model manager where email is the unique identifier for auth."""
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email address is required')
        email = self.normalize_email(email)
        extra_fields.setdefault('is_verified', True)
        extra_fields.setdefault('is_active', True)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', CustomUser.Role.ADMIN)
        extra_fields.setdefault('is_verified', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(email, password, **extra_fields)


class CustomUser(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = 'STUDENT', 'Student'
        TRAINER = 'TRAINER', 'Trainer'
        ADMIN = 'ADMIN', 'Administrator'

    username = models.CharField(max_length=150, unique=True)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    phone_number = models.CharField(max_length=20, blank=True)
    whatsapp_number = models.CharField(max_length=20, blank=True, default='')
    whatsapp_opt_in = models.BooleanField(default=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    profile_picture = models.ImageField(upload_to='profiles/', blank=True, null=True)
    timezone = models.CharField(max_length=64, default='Asia/Kolkata')
    reminder_minutes_before = models.PositiveIntegerField(default=30)
    is_verified = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CustomUserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"

    def save(self, *args, **kwargs):
        # Verification is globally disabled across the platform
        self.is_verified = True
        super().save(*args, **kwargs)

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_trainer(self):
        return self.role == self.Role.TRAINER

    @property
    def is_administrator(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def effective_whatsapp_number(self) -> str:
        if not self.whatsapp_opt_in:
            return ''
        return (self.whatsapp_number or self.phone_number or '').strip()


class StudentProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='student_profile')
    headline = models.CharField(max_length=255, blank=True, default='Aspiring Software & AI Engineer')
    bio = models.TextField(blank=True)
    education = models.CharField(max_length=255, blank=True)
    target_job_role = models.CharField(max_length=255, blank=True)
    github_url = models.URLField(blank=True)
    linkedin_url = models.URLField(blank=True)
    resume = models.FileField(upload_to='resumes/', blank=True, null=True)

    def __str__(self):
        return f"Student: {self.user.email}"


class TrainerProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='trainer_profile')
    title = models.CharField(max_length=255, default='Senior Technical Trainer & Industry Expert')
    bio = models.TextField(blank=True)
    expertise = models.CharField(max_length=255, blank=True, help_text="e.g. Python, Agentic AI, Deep Learning")
    years_of_experience = models.PositiveIntegerField(default=5)
    linkedin_url = models.URLField(blank=True)
    website_url = models.URLField(blank=True)
    is_featured = models.BooleanField(default=True)
    is_approved = models.BooleanField(default=True)

    def __str__(self):
        return f"Trainer: {self.user.email}"


@receiver(post_save, sender=CustomUser)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    if created:
        if instance.role == CustomUser.Role.STUDENT:
            StudentProfile.objects.create(user=instance)
        elif instance.role == CustomUser.Role.TRAINER:
            TrainerProfile.objects.create(user=instance)
        elif instance.role == CustomUser.Role.ADMIN:
            TrainerProfile.objects.create(user=instance)


class StudentPortfolio(models.Model):
    class Visibility(models.TextChoices):
        PUBLIC = 'PUBLIC', 'Public (Shareable URL)'
        UNLISTED = 'UNLISTED', 'Unlisted (Direct Link Only)'
        PRIVATE = 'PRIVATE', 'Private (Owner & Faculty Only)'

    student = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='portfolio')
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    headline = models.CharField(max_length=200, blank=True, default='AI & Full-Stack Software Developer')
    bio = models.TextField(blank=True)
    skills = models.CharField(max_length=500, blank=True)
    education = models.CharField(max_length=255, blank=True)
    experience_summary = models.TextField(blank=True)
    achievements = models.TextField(blank=True)
    github_url = models.URLField(blank=True)
    linkedin_url = models.URLField(blank=True)
    website_url = models.URLField(blank=True)
    custom_projects = models.JSONField(default=list, blank=True)
    include_lms_projects = models.BooleanField(default=True)
    include_certificates = models.BooleanField(default=True)
    visibility = models.CharField(max_length=20, choices=Visibility.choices, default=Visibility.PUBLIC)
    show_email = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.student.username or 'student') or 'student'
            self.slug = f"{base}-{uuid.uuid4().hex[:6]}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Portfolio ({self.student.email} -> /accounts/portfolio/{self.slug}/)"


class EmailOTPVerification(models.Model):
    """
    Stores 6-digit email verification OTPs for candidate signup and activation.
    Valid for 10 minutes with rate limiting protection.
    """
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='email_otps', null=True, blank=True)
    email = models.EmailField(db_index=True)
    otp_code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Email OTP Verification'
        verbose_name_plural = 'Email OTP Verifications'

    def __str__(self):
        return f"OTP {self.otp_code} for {self.email} (used={self.is_used}, expires={self.expires_at})"

    def is_valid(self):
        return not self.is_used and timezone.now() <= self.expires_at and self.attempts < 5

    @classmethod
    def generate_otp(cls, email: str, user=None):
        clean_email = email.lower().strip()
        # Invalidate any prior active OTPs for this email
        cls.objects.filter(email__iexact=clean_email, is_used=False).update(is_used=True)
        # Generate cryptographically secure 6-digit code
        code = f"{secrets.randbelow(900000) + 100000:06d}"
        expires_at = timezone.now() + timedelta(minutes=10)
        return cls.objects.create(
            user=user,
            email=clean_email,
            otp_code=code,
            expires_at=expires_at
        )


class DataExportAudit(models.Model):
    """Audit trail and expiring access tokens for self-service Student Learning Data Exports."""
    class Format(models.TextChoices):
        PDF = 'PDF', 'PDF Report'
        CSV = 'CSV', 'CSV Archive'
        JSON = 'JSON', 'JSON Data'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='data_exports')
    export_format = models.CharField(max_length=10, choices=Format.choices, default=Format.JSON)
    download_token = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField()
    downloaded_at = models.DateTimeField(null=True, blank=True)
    download_count = models.PositiveIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"Export {self.export_format} for {self.student.email} ({self.created_at:%Y-%m-%d})"

