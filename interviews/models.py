import uuid
from decimal import Decimal
from django.db import models
from django.conf import settings


class InterviewSession(models.Model):
    class Subject(models.TextChoices):
        PYTHON = 'PYTHON', 'Python Programming'
        MYSQL = 'MYSQL', 'MySQL & Database Architecture'
        AI = 'AI', 'Artificial Intelligence'
        ML = 'ML', 'Machine Learning'
        DEEP_LEARNING = 'DEEP_LEARNING', 'Deep Learning'
        PROMPT_ENGINEERING = 'PROMPT_ENGINEERING', 'Prompt Engineering'
        GENAI = 'GENAI', 'Generative AI'
        AGENTIC_AI = 'AGENTIC_AI', 'Agentic AI Systems'

    class Difficulty(models.TextChoices):
        BEGINNER = 'BEGINNER', 'Beginner'
        INTERMEDIATE = 'INTERMEDIATE', 'Intermediate'
        ADVANCED = 'ADVANCED', 'Advanced'

    class InterviewMode(models.TextChoices):
        PRACTICAL_CODING = 'PRACTICAL_CODING', 'Practical Coding Interview'
        TECHNICAL_THEORY = 'TECHNICAL_THEORY', 'Technical Theory Interview'
        BEHAVIORAL = 'BEHAVIORAL', 'HR & Behavioral Interview'

    class Status(models.TextChoices):
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        COMPLETED = 'COMPLETED', 'Completed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='interview_sessions')
    subject = models.CharField(max_length=50, choices=Subject.choices)
    difficulty = models.CharField(max_length=20, choices=Difficulty.choices, default=Difficulty.INTERMEDIATE)
    mode = models.CharField(max_length=30, choices=InterviewMode.choices, default=InterviewMode.TECHNICAL_THEORY)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_PROGRESS)
    overall_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    technical_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    problem_solving_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    coding_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    communication_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    explanation_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    attempt_number = models.PositiveIntegerField(default=1)
    strengths = models.TextField(blank=True)
    weaknesses = models.TextField(blank=True)
    improvement_plan = models.TextField(blank=True)
    feedback_summary = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.email} - {self.get_subject_display()} ({self.get_difficulty_display()})"


class InterviewQuestion(models.Model):
    session = models.ForeignKey(InterviewSession, on_delete=models.CASCADE, related_name='questions')
    order = models.PositiveIntegerField(default=1)
    question_text = models.TextField()
    code_snippet = models.TextField(blank=True)
    ideal_concept = models.TextField(blank=True)
    is_coding = models.BooleanField(default=False)
    coding_language = models.CharField(max_length=20, default='python')
    starter_code = models.TextField(blank=True)
    test_cases = models.JSONField(default=list, blank=True)
    difficulty_level = models.CharField(max_length=20, default='INTERMEDIATE')
    is_answered = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"Q{self.order}: {self.question_text[:50]}"


class InterviewAnswer(models.Model):
    question = models.OneToOneField(InterviewQuestion, on_delete=models.CASCADE, related_name='answer')
    user_answer = models.TextField()
    submitted_code = models.TextField(blank=True)
    code_execution_output = models.TextField(blank=True)
    tests_passed = models.PositiveIntegerField(default=0)
    tests_total = models.PositiveIntegerField(default=0)
    score = models.PositiveIntegerField(default=0, help_text="0 to 100")
    technical_score = models.PositiveIntegerField(default=0)
    problem_solving_score = models.PositiveIntegerField(default=0)
    coding_score = models.PositiveIntegerField(default=0)
    communication_score = models.PositiveIntegerField(default=0)
    explanation_score = models.PositiveIntegerField(default=0)
    conceptual_errors = models.TextField(blank=True)
    explanation = models.TextField(blank=True)
    ideal_answer = models.TextField(blank=True)
    improvement_tips = models.TextField(blank=True)
    evaluated_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Score {self.score}/100 for Q{self.question.order}"


class EvaluationConfig(models.Model):
    """Administrator-configured rubric weights and retake policy for mock interviews."""
    technical_weight = models.PositiveIntegerField(default=30)
    problem_solving_weight = models.PositiveIntegerField(default=25)
    coding_weight = models.PositiveIntegerField(default=20)
    communication_weight = models.PositiveIntegerField(default=15)
    explanation_weight = models.PositiveIntegerField(default=10)
    passing_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('60.00'))
    max_retakes = models.PositiveIntegerField(default=5, help_text="Maximum retakes allowed per subject/difficulty (0 = unlimited)")
    retake_cooldown_hours = models.PositiveIntegerField(default=0, help_text="Minimum hours between retakes")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_active(cls):
        obj = cls.objects.first()
        if obj is None:
            obj = cls.objects.create()
        return obj

    def __str__(self):
        return f"Interview Rubric Config (Pass >= {self.passing_score}%)"


class JobReadinessCriteria(models.Model):
    """Administrator-configured job readiness & eligibility thresholds."""
    min_course_completion_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('75.00'))
    min_mock_interview_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('60.00'))
    min_assignments_completed = models.PositiveIntegerField(default=0)
    min_quiz_score_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('50.00'))
    require_resume = models.BooleanField(default=True)
    require_soft_skills_assessment = models.BooleanField(default=False)
    min_soft_skills_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('60.00'))
    require_technical_clearance = models.BooleanField(default=True)
    auto_mark_pending_review = models.BooleanField(
        default=False,
        help_text="If checked, students meeting automatic metrics enter Pending Review for trainer/admin approval before becoming Eligible.",
    )
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_active(cls):
        obj = cls.objects.first()
        if obj is None:
            obj = cls.objects.create()
        return obj

    def __str__(self):
        return f"Readiness Criteria (Course >= {self.min_course_completion_pct}%, Interview >= {self.min_mock_interview_score}%)"


class StudentJobReadiness(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = 'NOT_STARTED', 'Not Started'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        PENDING_REVIEW = 'PENDING_REVIEW', 'Pending Review'
        ELIGIBLE = 'ELIGIBLE', 'Eligible'
        NOT_ELIGIBLE = 'NOT_ELIGIBLE', 'Not Eligible'

    student = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='job_readiness')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    evaluation_snapshot = models.JSONField(default=dict, blank=True)
    soft_skills_completed = models.BooleanField(default=False)
    soft_skills_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    technical_cleared = models.BooleanField(default=False)
    is_manual_override = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_readiness')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    auto_evaluated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.student.email} - {self.get_status_display()}"


class StudentResumeProfile(models.Model):
    class ReviewStatus(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        SUBMITTED_FOR_REVIEW = 'SUBMITTED_FOR_REVIEW', 'Submitted for Review'
        CHANGES_REQUESTED = 'CHANGES_REQUESTED', 'Changes Requested'
        APPROVED = 'APPROVED', 'Trainer Approved'

    student = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='resume_profile')
    full_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    location = models.CharField(max_length=150, blank=True)
    linkedin_url = models.URLField(max_length=300, blank=True)
    github_url = models.URLField(max_length=300, blank=True)
    portfolio_url = models.URLField(max_length=300, blank=True)
    summary = models.TextField(blank=True)
    skills = models.CharField(max_length=500, blank=True, help_text="Comma-separated technical skills")
    education = models.CharField(max_length=255, blank=True)
    experience_years = models.DecimalField(max_digits=4, decimal_places=1, default=Decimal('0.0'))
    experience_summary = models.TextField(blank=True)
    target_role = models.CharField(max_length=150, blank=True)
    education_entries = models.JSONField(default=list, blank=True)
    projects = models.JSONField(default=list, blank=True)
    certifications = models.JSONField(default=list, blank=True)
    experience_entries = models.JSONField(default=list, blank=True)
    uploaded_resume_file = models.FileField(upload_to='resumes/builder/', blank=True, null=True)
    resume_text = models.TextField(blank=True)
    soft_skills_notes = models.TextField(blank=True)
    ai_analysis_report = models.JSONField(default=dict, blank=True)
    review_status = models.CharField(max_length=30, choices=ReviewStatus.choices, default=ReviewStatus.DRAFT)
    trainer_feedback = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_resumes'
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    last_analyzed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def compile_ats_text(self) -> str:
        lines = []
        display_name = self.full_name or self.student.get_full_name() or self.student.username
        lines.append(f"{display_name} | {self.target_role or 'AI & Software Developer'}")
        lines.append(f"Contact: {self.student.email} | {self.phone} | {self.location}")
        if self.summary:
            lines.append(f"Summary: {self.summary}")
        if self.skills:
            lines.append(f"Technical Skills: {self.skills}")
        for exp in (self.experience_entries or []):
            lines.append(f"Experience: {exp.get('role', '')} at {exp.get('company', '')} ({exp.get('period', '')}) - {exp.get('highlights', '')}")
        if self.experience_summary:
            lines.append(f"Experience Summary: {self.experience_summary}")
        for proj in (self.projects or []):
            lines.append(f"Projects: {proj.get('title', '')} [{proj.get('tech_stack', '')}] - {proj.get('summary', '')}")
        if self.education:
            lines.append(f"Education: {self.education}")
        for edu in (self.education_entries or []):
            lines.append(f"Education: {edu.get('degree', '')} - {edu.get('institution', '')} ({edu.get('period', '')}) {edu.get('score', '')}")
        for cert in (self.certifications or []):
            lines.append(f"Certifications: {cert.get('title', '')} ({cert.get('issuer', '')}, {cert.get('year', '')})")
        return "\n".join(ln for ln in lines if ln.strip())

    def __str__(self):
        return f"Career Profile: {self.student.email}"


class JobOpportunity(models.Model):
    """
    Career assistance job listings unlocked for students who clear AI Mock Interviews and readiness criteria.
    """
    title = models.CharField(max_length=200)
    company_name = models.CharField(max_length=150)
    location = models.CharField(max_length=150, default='Bengaluru / Remote')
    experience_required = models.CharField(max_length=100, default='0–2 Years / Fresher')
    educational_qualifications = models.CharField(max_length=255, default='Any Graduate / B.Tech / MCA / B.Sc CS')
    required_skills = models.CharField(max_length=300, help_text='Comma-separated skills e.g. Python, Django, RAG, SQL')
    salary_info = models.CharField(max_length=120, blank=True, help_text='Verified compensation range, if disclosed')
    application_deadline = models.DateField(null=True, blank=True)
    description = models.TextField()
    eligibility_criteria = models.TextField(blank=True, help_text='Specific role eligibility requirements')
    apply_url = models.URLField(max_length=500)
    company_website = models.URLField(max_length=500, blank=True)
    min_interview_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('60.00'))
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='published_jobs'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'Job Opportunities'
        ordering = ['-created_at']

    def skills_list(self):
        return [s.strip() for s in self.required_skills.split(',') if s.strip()]

    def __str__(self):
        return f"{self.title} at {self.company_name}"


class JobApplication(models.Model):
    class Status(models.TextChoices):
        RECOMMENDED = 'RECOMMENDED', 'Recommended'
        APPLIED = 'APPLIED', 'Applied'
        INTERVIEW_SCHEDULED = 'INTERVIEW_SCHEDULED', 'Interview Scheduled'
        SELECTED = 'SELECTED', 'Selected'
        REJECTED = 'REJECTED', 'Rejected'
        CLOSED = 'CLOSED', 'Closed'

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='job_applications')
    job = models.ForeignKey(JobOpportunity, on_delete=models.CASCADE, related_name='applications')
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.APPLIED)
    match_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    missing_skills = models.JSONField(default=list, blank=True)
    resume_used = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    employer_decision_verified = models.BooleanField(
        default=False,
        help_text="Distinguishes student self-reported status from verified employer outcome.",
    )
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        unique_together = ('student', 'job')

    def __str__(self):
        return f"{self.student.email} -> {self.job.title} ({self.status})"


class CareerNotification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='career_notifications')
    title = models.CharField(max_length=200)
    message = models.TextField()
    link_url = models.CharField(max_length=300, blank=True)
    notification_type = models.CharField(max_length=40, default='JOB_ALERT')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.email}: {self.title}"


class MentorshipSlot(models.Model):
    trainer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='mentorship_slots')
    topic_focus = models.CharField(max_length=150, default='1-on-1 Career & Technical Mentorship')
    slot_date = models.DateField()
    start_time = models.TimeField()
    duration_minutes = models.PositiveIntegerField(default=30)
    meeting_link = models.URLField(max_length=500, blank=True)
    is_booked = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['slot_date', 'start_time']

    def __str__(self):
        return f"Slot ({self.trainer.email}): {self.slot_date} {self.start_time.strftime('%H:%M')}"


class MentorshipBooking(models.Model):
    class Topic(models.TextChoices):
        RESUME_REVIEW = 'RESUME_REVIEW', 'Resume Review'
        TECHNICAL_PREP = 'TECHNICAL_PREP', 'Technical Interview Preparation'
        PROJECT_DISCUSSION = 'PROJECT_DISCUSSION', 'Project Architecture Discussion'
        SOFT_SKILLS = 'SOFT_SKILLS', 'Soft-Skills Improvement'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Approval'
        APPROVED = 'APPROVED', 'Approved'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='mentorship_bookings')
    slot = models.OneToOneField(MentorshipSlot, on_delete=models.SET_NULL, null=True, blank=True, related_name='booking')
    trainer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='trainer_mentorship_bookings')
    topic = models.CharField(max_length=30, choices=Topic.choices, default=Topic.TECHNICAL_PREP)
    student_notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    trainer_feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.student.email} <-> {self.trainer.email} ({self.get_topic_display()})"
