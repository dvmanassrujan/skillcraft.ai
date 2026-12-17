import uuid
from decimal import Decimal
from django.db import models
from django.utils.text import slugify
from django.conf import settings


class ContentStatus(models.TextChoices):
    DRAFT = 'DRAFT', 'Draft'
    UNDER_REVIEW = 'UNDER_REVIEW', 'Under Review'
    APPROVED = 'APPROVED', 'Approved'
    PUBLISHED = 'PUBLISHED', 'Published'
    ARCHIVED = 'ARCHIVED', 'Archived'


class CourseCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    description = models.TextField(blank=True)
    icon_name = models.CharField(max_length=50, default='bi-code-slash', help_text="Bootstrap icon class")
    order = models.PositiveIntegerField(default=1)

    class Meta:
        verbose_name_plural = 'Course Categories'
        ordering = ['order', 'name']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Course(models.Model):
    class Difficulty(models.TextChoices):
        BEGINNER = 'BEGINNER', 'Beginner'
        INTERMEDIATE = 'INTERMEDIATE', 'Intermediate'
        ADVANCED = 'ADVANCED', 'Advanced'
        ALL_LEVELS = 'ALL_LEVELS', 'All Levels'

    title = models.CharField(max_length=200, unique=True)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    category = models.ForeignKey(CourseCategory, on_delete=models.CASCADE, related_name='courses')
    trainer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_courses'
    )
    tagline = models.CharField(max_length=255, blank=True)
    description = models.TextField()
    thumbnail = models.ImageField(upload_to='courses/thumbnails/', blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('5000.00'))
    duration_hours = models.PositiveIntegerField(default=30)
    difficulty = models.CharField(max_length=20, choices=Difficulty.choices, default=Difficulty.ALL_LEVELS)
    learning_objectives = models.JSONField(default=list, blank=True, help_text="List of bullet points")
    skills_covered = models.JSONField(default=list, blank=True, help_text="Verified skills developed in this course")
    prerequisites = models.TextField(blank=True)
    final_outcome = models.TextField(blank=True)
    final_project = models.TextField(blank=True)
    content_status = models.CharField(
        max_length=20,
        choices=ContentStatus.choices,
        default=ContentStatus.PUBLISHED,
    )
    completion_lesson_weight = models.PositiveIntegerField(default=100)
    completion_assignment_weight = models.PositiveIntegerField(default=0)
    completion_quiz_weight = models.PositiveIntegerField(default=0)
    completion_project_weight = models.PositiveIntegerField(default=0)
    completion_assessment_weight = models.PositiveIntegerField(default=0)
    prerequisite_courses = models.ManyToManyField(
        'self',
        symmetrical=False,
        blank=True,
        related_name='unlocks_courses',
        help_text="Recommended or required prior courses",
    )
    required_skill_level = models.CharField(
        max_length=20,
        choices=Difficulty.choices,
        blank=True,
        default='',
        help_text="Minimum recommended entry level",
    )
    prerequisite_skills = models.JSONField(default=list, blank=True, help_text="Foundational skills recommended before enrollment")
    learning_format = models.CharField(
        max_length=20,
        choices=[
            ('HYBRID', 'Live + Recorded'),
            ('LIVE', 'Live Instructor'),
            ('SELF_PACED', 'Self-Paced Recorded'),
        ],
        default='HYBRID',
    )
    access_duration_days = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Leave blank for lifetime access",
    )
    max_capacity = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Optional seat cap for enrollment capacity; blank means unlimited",
    )
    waitlist_acceptance_hours = models.PositiveIntegerField(
        default=24,
        help_text="Hours a waitlisted student has to claim an offered seat",
    )
    min_completion_for_review = models.PositiveIntegerField(
        default=0,
        help_text="Minimum completion percentage required before submitting a verified review",
    )
    is_published = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

    @property
    def total_lessons(self):
        return sum(module.lessons.filter(is_published=True).count() for module in self.modules.all())

    @property
    def total_duration_minutes(self):
        total_seconds = sum(
            lesson.duration_seconds
            for module in self.modules.all()
            for lesson in module.lessons.all()
        )
        return total_seconds // 60

    @property
    def average_rating(self):
        reviews = list(self.reviews.all())
        if not reviews:
            return None
        return round(sum(r.rating for r in reviews) / len(reviews), 1)


class LearningLevel(models.Model):
    class Name(models.TextChoices):
        BEGINNER = 'BEGINNER', 'Beginner'
        INTERMEDIATE = 'INTERMEDIATE', 'Intermediate'
        ADVANCED = 'ADVANCED', 'Advanced'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='learning_levels')
    name = models.CharField(max_length=20, choices=Name.choices)
    slug = models.SlugField(max_length=40, blank=True)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=1)
    learning_objectives = models.JSONField(default=list, blank=True)
    prerequisites = models.TextField(blank=True)
    content_status = models.CharField(
        max_length=20,
        choices=ContentStatus.choices,
        default=ContentStatus.PUBLISHED,
    )

    class Meta:
        ordering = ['order', 'id']
        unique_together = ('course', 'name')

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.course.title} - {self.get_name_display()}"


class Module(models.Model):
    class ReleaseMode(models.TextChoices):
        IMMEDIATE = 'IMMEDIATE', 'Immediate Access'
        FIXED_DATE = 'FIXED_DATE', 'On Specific Date'
        DAYS_AFTER_ENROLLMENT = 'DAYS_AFTER_ENROLLMENT', 'Days After Enrollment'
        AFTER_PREVIOUS_MODULE = 'AFTER_PREVIOUS_MODULE', 'After Completing Previous Module'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='modules')
    learning_level = models.ForeignKey(
        LearningLevel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='modules',
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=1)
    level = models.CharField(
        max_length=20,
        choices=LearningLevel.Name.choices,
        default=LearningLevel.Name.BEGINNER,
    )
    learning_objectives = models.JSONField(default=list, blank=True)
    prerequisites = models.TextField(blank=True)
    topics = models.JSONField(default=list, blank=True)
    is_published = models.BooleanField(default=True)
    content_status = models.CharField(
        max_length=20,
        choices=ContentStatus.choices,
        default=ContentStatus.PUBLISHED,
    )
    release_mode = models.CharField(max_length=30, choices=ReleaseMode.choices, default=ReleaseMode.IMMEDIATE)
    release_at = models.DateTimeField(null=True, blank=True)
    release_days_after_enrollment = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.course.title} - Module {self.order}: {self.title}"


class Lesson(models.Model):
    module = models.ForeignKey(Module, on_delete=models.CASCADE, related_name='lessons')
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, blank=True)
    description = models.TextField(blank=True)
    learning_objectives = models.JSONField(default=list, blank=True)
    prerequisites = models.TextField(blank=True)
    topics = models.JSONField(default=list, blank=True)
    content = models.TextField(blank=True)
    code_examples = models.JSONField(default=list, blank=True)
    exercises = models.JSONField(default=list, blank=True)
    exercise_solution = models.TextField(blank=True)
    quiz_data = models.JSONField(default=list, blank=True)
    order = models.PositiveIntegerField(default=1)
    duration_seconds = models.PositiveIntegerField(default=0, help_text="Duration in seconds")
    is_free_preview = models.BooleanField(default=False)
    is_published = models.BooleanField(default=True)
    content_status = models.CharField(
        max_length=20,
        choices=ContentStatus.choices,
        default=ContentStatus.PUBLISHED,
    )
    downloadable_material = models.FileField(upload_to='materials/', blank=True, null=True)
    release_at = models.DateTimeField(null=True, blank=True)
    release_days_after_enrollment = models.PositiveIntegerField(default=0)
    prerequisite_lesson = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='unlocks_lessons',
        help_text="Optional lesson that must be completed before accessing this lesson",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'id']

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title) or f"lesson-{uuid.uuid4().hex[:8]}"
            self.slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.module.course.title} - {self.title}"

    @property
    def formatted_duration(self):
        mins = self.duration_seconds // 60
        secs = self.duration_seconds % 60
        return f"{mins}:{secs:02d}"


class ComboPackage(models.Model):
    title = models.CharField(max_length=200, default='Complete Tech & AI Mastery Combo Package')
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    tagline = models.CharField(max_length=255, default='All 13 Comprehensive Courses – Complete Career Track from Python to Agentic AI')
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('20000.00'))
    courses = models.ManyToManyField(Course, related_name='combo_packages')
    thumbnail = models.ImageField(upload_to='combos/thumbnails/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} (₹{self.price})"

    @property
    def total_individual_price(self):
        return sum(c.price for c in self.courses.all())

    @property
    def total_savings(self):
        total = self.total_individual_price
        if total > self.price:
            return total - self.price
        return Decimal('0.00')

    @property
    def savings_percentage(self):
        total = self.total_individual_price
        if total > 0 and self.total_savings > 0:
            return round((self.total_savings / total) * 100)
        return 0


class CourseReview(models.Model):
    class IssueCategory(models.TextChoices):
        NONE = '', 'No Issue / General Praise'
        PACING = 'PACING', 'Pacing & Clarity'
        AUDIO_VIDEO = 'AUDIO_VIDEO', 'Audio / Video Quality'
        SYLLABUS_GAP = 'SYLLABUS_GAP', 'Syllabus / Depth Gap'
        LAB_ISSUES = 'LAB_ISSUES', 'Labs / Assignments'
        OTHER = 'OTHER', 'Other Feedback'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    rating = models.PositiveSmallIntegerField(default=5)
    comment = models.TextField()
    issue_category = models.CharField(max_length=25, choices=IssueCategory.choices, blank=True, default='')
    is_verified_enrollment = models.BooleanField(default=True)
    is_approved = models.BooleanField(default=True)
    is_flagged = models.BooleanField(default=False)
    moderation_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('course', 'user')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.email} - {self.course.title} ({self.rating} stars)"


class CourseReviewReport(models.Model):
    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Open'
        RESOLVED = 'RESOLVED', 'Resolved'
        DISMISSED = 'DISMISSED', 'Dismissed'

    review = models.ForeignKey(CourseReview, on_delete=models.CASCADE, related_name='reports')
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='review_reports')
    reason = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='resolved_review_reports'
    )
    resolution_notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('review', 'reporter')
        ordering = ['-created_at']


class CourseReviewModerationLog(models.Model):
    review = models.ForeignKey(CourseReview, on_delete=models.CASCADE, related_name='moderation_logs')
    moderator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='review_moderations'
    )
    action = models.CharField(max_length=40)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class ForumThread(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='forum_threads')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='forum_threads')
    title = models.CharField(max_length=200)
    body = models.TextField()
    resource_url = models.URLField(max_length=500, blank=True)
    attachment = models.FileField(upload_to='forum_attachments/', blank=True, null=True)
    is_announcement = models.BooleanField(default=False)
    is_pinned = models.BooleanField(default=False)
    is_hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_pinned', '-is_announcement', '-created_at']

    def __str__(self):
        return f"[{self.course.title}] {self.title}"


class ForumReply(models.Model):
    thread = models.ForeignKey(ForumThread, on_delete=models.CASCADE, related_name='replies')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='forum_replies')
    body = models.TextField()
    resource_url = models.URLField(max_length=500, blank=True)
    is_hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"Reply by {self.author.email} on {self.thread.title}"


class ForumReport(models.Model):
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='forum_reports')
    thread = models.ForeignKey(ForumThread, on_delete=models.CASCADE, null=True, blank=True, related_name='reports')
    reply = models.ForeignKey(ForumReply, on_delete=models.CASCADE, null=True, blank=True, related_name='reports')
    reason = models.CharField(max_length=255)
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['is_resolved', '-created_at']

    def __str__(self):
        return f"Report by {self.reporter.email}: {self.reason[:40]}"


class ContentReleaseOverride(models.Model):
    """Allows trainers or admins to manually unlock scheduled drip content for a student."""
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='content_release_overrides')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='release_overrides')
    module = models.ForeignKey(Module, on_delete=models.CASCADE, null=True, blank=True, related_name='release_overrides')
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, null=True, blank=True, related_name='release_overrides')
    unlocked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='granted_release_overrides'
    )
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        target = self.lesson or self.module or self.course
        return f"Drip Override: {self.student.email} -> {target}"


class CourseInstructor(models.Model):
    """Multi-instructor collaboration assignments with scoped module/grading/live-class permissions."""
    class InstructorRole(models.TextChoices):
        PRIMARY = 'PRIMARY', 'Primary Instructor'
        ASSISTANT = 'ASSISTANT', 'Assistant Instructor'
        MODULE_LEAD = 'MODULE_LEAD', 'Module-Specific Instructor'
        GRADER = 'GRADER', 'Assessment Evaluator'

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='course_instructors')
    instructor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='collaborating_courses')
    role = models.CharField(max_length=25, choices=InstructorRole.choices, default=InstructorRole.ASSISTANT)
    assigned_modules = models.ManyToManyField(Module, blank=True, related_name='assigned_instructors')
    can_edit_content = models.BooleanField(default=True)
    can_grade_assignments = models.BooleanField(default=True)
    can_manage_live_classes = models.BooleanField(default=True)
    can_resolve_doubts = models.BooleanField(default=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_course_collaborators'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('course', 'instructor')
        ordering = ['role', 'created_at']

    def __str__(self):
        return f"{self.instructor.email} -> {self.course.title} ({self.get_role_display()})"


class InstructorActivityLog(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='instructor_activity_logs')
    instructor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='course_activity_logs'
    )
    action = models.CharField(max_length=80)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.action} on {self.course.title}"
