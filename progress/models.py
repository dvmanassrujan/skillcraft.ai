from django.db import models
from django.conf import settings
from decimal import Decimal


class LessonProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='lesson_progresses')
    lesson = models.ForeignKey('courses.Lesson', on_delete=models.CASCADE, related_name='student_progresses')
    is_completed = models.BooleanField(default=False)
    last_playback_position = models.PositiveIntegerField(default=0, help_text="Seconds into video")
    watched_duration_seconds = models.PositiveIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'lesson')
        indexes = [
            models.Index(fields=['user', 'lesson']),
        ]

    def __str__(self):
        status = "Completed" if self.is_completed else f"{self.last_playback_position}s"
        return f"{self.user.email} - {self.lesson.title}: {status}"


class CourseProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='course_progresses')
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='student_progresses')
    completed_lessons_count = models.PositiveIntegerField(default=0)
    total_lessons_count = models.PositiveIntegerField(default=0)
    completion_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_accessed_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'course')
        indexes = [
            models.Index(fields=['user', 'course']),
        ]

    def __str__(self):
        return f"{self.user.email} - {self.course.title}: {self.completion_percentage}%"

    def recalculate(self):
        """
        Dynamically recalculates course completion percentage based on published lessons.
        """
        from assessments.models import (
            AssignmentSubmission,
            QuizAttempt,
            StudentProjectSubmission,
            CodingAssessmentAttempt,
        )
        from courses.models import ContentStatus

        published_lessons = [
            lesson.id
            for module in self.course.modules.filter(
                is_published=True,
                content_status=ContentStatus.PUBLISHED,
            )
            for lesson in module.lessons.filter(
                is_published=True,
                content_status=ContentStatus.PUBLISHED,
            )
        ]
        self.total_lessons_count = len(published_lessons)
        if self.total_lessons_count == 0:
            self.completion_percentage = Decimal('0.00')
            self.is_completed = False
            self.completed_lessons_count = 0
        else:
            completed_count = LessonProgress.objects.filter(
                user=self.user,
                lesson_id__in=published_lessons,
                is_completed=True
            ).count()
            self.completed_lessons_count = completed_count
            self.completed_lessons_count = completed_count

        lesson_score = (
            (Decimal(self.completed_lessons_count) / Decimal(self.total_lessons_count)) * Decimal('100.00')
            if self.total_lessons_count
            else Decimal('0.00')
        )

        assignments = self.course.assignments.all()
        assignment_total = assignments.count()
        assignment_done = AssignmentSubmission.objects.filter(
            student=self.user,
            assignment__course=self.course,
        ).count()
        assignment_score = (
            (Decimal(assignment_done) / Decimal(assignment_total)) * Decimal('100.00')
            if assignment_total
            else Decimal('0.00')
        )

        module_quizzes = self.course.quizzes.filter(module__isnull=False)
        quiz_total = module_quizzes.count()
        quiz_done = QuizAttempt.objects.filter(
            student=self.user,
            quiz__course=self.course,
            quiz__module__isnull=False,
            passed=True,
        ).values('quiz_id').distinct().count()
        quiz_score = (
            (Decimal(quiz_done) / Decimal(quiz_total)) * Decimal('100.00')
            if quiz_total
            else Decimal('0.00')
        )

        projects = self.course.practical_projects.all()
        project_total = projects.count()
        project_done = StudentProjectSubmission.objects.filter(
            student=self.user,
            project__course=self.course,
            status=StudentProjectSubmission.Status.APPROVED,
        ).count()
        project_score = (
            (Decimal(project_done) / Decimal(project_total)) * Decimal('100.00')
            if project_total
            else Decimal('0.00')
        )

        coding_assessments = self.course.coding_assessments.filter(is_published=True)
        coding_total = coding_assessments.count()
        coding_done = CodingAssessmentAttempt.objects.filter(
            student=self.user,
            assessment__course=self.course,
            assessment__is_published=True,
            passed=True,
        ).values('assessment_id').distinct().count()
        assessment_score = (
            (Decimal(coding_done) / Decimal(coding_total)) * Decimal('100.00')
            if coding_total
            else Decimal('0.00')
        )
        if coding_total == 0:
            final_quiz = self.course.quizzes.filter(module__isnull=True).first()
            if final_quiz:
                assessment_score = Decimal('100.00') if QuizAttempt.objects.filter(
                    student=self.user,
                    quiz=final_quiz,
                    passed=True,
                ).exists() else Decimal('0.00')

        weights = [
            ('lesson', self.course.completion_lesson_weight, lesson_score),
            ('assignment', self.course.completion_assignment_weight, assignment_score),
            ('quiz', self.course.completion_quiz_weight, quiz_score),
            ('project', self.course.completion_project_weight, project_score),
            ('assessment', self.course.completion_assessment_weight, assessment_score),
        ]
        weight_total = sum(weight for _, weight, _ in weights)
        if weight_total == 0:
            weight_total = 100
            weights = [('lesson', 100, lesson_score)]
        weighted_score = sum(
            Decimal(weight) * score
            for _, weight, score in weights
        ) / Decimal(weight_total)
        self.completion_percentage = min(Decimal('100.00'), round(weighted_score, 2))

        if self.completion_percentage >= Decimal('100.00'):
            self.is_completed = True
            if not self.completed_at:
                from django.utils import timezone
                self.completed_at = timezone.now()
        else:
            self.is_completed = False

        self.save()
        return self.completion_percentage


class StudyGoal(models.Model):
    class Priority(models.TextChoices):
        HIGH = 'HIGH', 'High'
        MEDIUM = 'MEDIUM', 'Medium'
        LOW = 'LOW', 'Low'

    class Status(models.TextChoices):
        PLANNED = 'PLANNED', 'Planned'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        COMPLETED = 'COMPLETED', 'Completed'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='study_goals')
    course = models.ForeignKey('courses.Course', on_delete=models.SET_NULL, null=True, blank=True, related_name='study_goals')
    title = models.CharField(max_length=200)
    notes = models.TextField(blank=True)
    target_date = models.DateField()
    estimated_minutes = models.PositiveIntegerField(default=45)
    priority = models.CharField(max_length=15, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['status', 'target_date', '-priority']

    def __str__(self):
        return f"{self.user.email}: {self.title} ({self.target_date})"


class StudySchedulePreference(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='study_preference')
    weekly_hours_target = models.PositiveIntegerField(default=10)
    preferred_days = models.CharField(max_length=120, default='Mon, Tue, Wed, Thu, Fri')
    daily_study_slot = models.CharField(max_length=60, default='07:00 PM - 08:30 PM')
    reminder_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_for_user(cls, user):
        obj, _ = cls.objects.get_or_create(user=user)
        return obj

    def __str__(self):
        return f"Planner Preferences ({self.user.email}: {self.weekly_hours_target}h/wk)"


class GamificationConfig(models.Model):
    """Administrator-configured points awarded per learning & career milestone."""
    lesson_completed_points = models.PositiveIntegerField(default=10)
    assignment_submitted_points = models.PositiveIntegerField(default=25)
    quiz_passed_points = models.PositiveIntegerField(default=30)
    project_approved_points = models.PositiveIntegerField(default=100)
    mock_interview_cleared_points = models.PositiveIntegerField(default=50)
    course_completed_points = models.PositiveIntegerField(default=150)
    referral_bonus_points = models.PositiveIntegerField(default=40)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_active(cls):
        obj = cls.objects.first()
        if obj is None:
            obj = cls.objects.create()
        return obj

    def __str__(self):
        return f"Gamification Rewards (Course={self.course_completed_points} pts)"


class AchievementBadge(models.Model):
    class Category(models.TextChoices):
        LEARNING = 'LEARNING', 'Learning Milestone'
        ASSIGNMENT = 'ASSIGNMENT', 'Assignment Reward'
        QUIZ = 'QUIZ', 'Quiz Mastery'
        PROJECT = 'PROJECT', 'Capstone Project'
        MOCK_INTERVIEW = 'MOCK_INTERVIEW', 'Mock Interview Achievement'
        COURSE_COMPLETION = 'COURSE_COMPLETION', 'Course Completion'
        COMMUNITY = 'COMMUNITY', 'Community & Referral'

    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField()
    category = models.CharField(max_length=25, choices=Category.choices, default=Category.LEARNING)
    icon_class = models.CharField(max_length=50, default='bi-award-fill')
    points_bonus = models.PositiveIntegerField(default=50)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} (+{self.points_bonus} pts)"


class PointTransaction(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='point_transactions')
    source_key = models.CharField(max_length=120)
    reason = models.CharField(max_length=200)
    points = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'source_key')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.email}: +{self.points} pts ({self.reason})"


class StudentBadge(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='earned_badges')
    badge = models.ForeignKey(AchievementBadge, on_delete=models.CASCADE, related_name='awards')
    awarded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('student', 'badge')
        ordering = ['-awarded_at']

    def __str__(self):
        return f"{self.student.email} earned {self.badge.name}"


class CourseCompetency(models.Model):
    """Measurable course/module learning outcome linked to real assignments, quizzes, and projects."""
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='competencies')
    module = models.ForeignKey('courses.Module', on_delete=models.SET_NULL, null=True, blank=True, related_name='competencies')
    title = models.CharField(max_length=180)
    outcome_statement = models.TextField(blank=True)
    minimum_pass_score = models.PositiveIntegerField(default=60)
    assignments = models.ManyToManyField('assessments.Assignment', blank=True, related_name='mapped_competencies')
    quizzes = models.ManyToManyField('assessments.Quiz', blank=True, related_name='mapped_competencies')
    projects = models.ManyToManyField('assessments.PracticalProject', blank=True, related_name='mapped_competencies')
    order = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['course', 'order', 'id']

    def __str__(self):
        return f"{self.course.title}: {self.title}"


class StudentCompetencyRecord(models.Model):
    """Evidence-backed student proficiency (never mastered solely from watching videos)."""
    class ProficiencyStatus(models.TextChoices):
        NOT_STARTED = 'NOT_STARTED', 'Not Yet Evidenced'
        DEVELOPING = 'DEVELOPING', 'Developing'
        DEMONSTRATED = 'DEMONSTRATED', 'Demonstrated'
        NEEDS_REVIEW = 'NEEDS_REVIEW', 'Needs Trainer Review'

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='competency_records')
    competency = models.ForeignKey(CourseCompetency, on_delete=models.CASCADE, related_name='student_records')
    evidence_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    proficiency_status = models.CharField(
        max_length=25, choices=ProficiencyStatus.choices, default=ProficiencyStatus.NOT_STARTED
    )
    evidence_summary = models.JSONField(default=dict, blank=True)
    trainer_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_competencies'
    )
    trainer_notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('student', 'competency')
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.student.email} -> {self.competency.title}: {self.proficiency_status} ({self.evidence_score}%)"
