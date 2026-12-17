from django.db import models
from django.conf import settings
from decimal import Decimal


class Assignment(models.Model):
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='assignments')
    module = models.ForeignKey('courses.Module', on_delete=models.SET_NULL, null=True, blank=True, related_name='assignments')
    title = models.CharField(max_length=200)
    instructions = models.TextField()
    evaluation_criteria = models.TextField(blank=True, help_text="Grading rubric and deliverables checklist")
    reference_file = models.FileField(upload_to='assignments/reference/', blank=True, null=True)
    due_date = models.DateTimeField(null=True, blank=True)
    release_at = models.DateTimeField(null=True, blank=True)
    release_days_after_enrollment = models.PositiveIntegerField(default=0)
    max_marks = models.PositiveIntegerField(default=100)
    allow_resubmission = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_assignments'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.course.title} - {self.title}"


class AssignmentSubmission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='assignment_submissions')
    submission_text = models.TextField(blank=True)
    github_url = models.URLField(max_length=500, blank=True)
    submitted_file = models.FileField(upload_to='assignments/submissions/', blank=True, null=True)
    marks_obtained = models.PositiveIntegerField(null=True, blank=True)
    trainer_feedback = models.TextField(blank=True)
    is_graded = models.BooleanField(default=False)
    resubmission_requested = models.BooleanField(default=False)
    submission_count = models.PositiveIntegerField(default=1)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='graded_assignments'
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('assignment', 'student')
        ordering = ['-submitted_at']

    def __str__(self):
        return f"{self.student.email} - {self.assignment.title}"


class Quiz(models.Model):
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='quizzes')
    module = models.ForeignKey('courses.Module', on_delete=models.SET_NULL, null=True, blank=True, related_name='quizzes')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    pass_percentage = models.PositiveIntegerField(default=60)
    time_limit_minutes = models.PositiveIntegerField(default=20)
    is_diagnostic = models.BooleanField(
        default=False,
        help_text="Pre-enrollment diagnostic readiness assessment open prior to enrollment",
    )
    release_at = models.DateTimeField(null=True, blank=True)
    release_days_after_enrollment = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Quizzes'

    def __str__(self):
        return f"{self.course.title} - {self.title}"

    @property
    def total_marks(self):
        return sum(q.marks for q in self.questions.all())


class QuizQuestion(models.Model):
    class Choice(models.TextChoices):
        A = 'A', 'Option A'
        B = 'B', 'Option B'
        C = 'C', 'Option C'
        D = 'D', 'Option D'

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='questions')
    question_text = models.TextField()
    option_a = models.CharField(max_length=300)
    option_b = models.CharField(max_length=300)
    option_c = models.CharField(max_length=300)
    option_d = models.CharField(max_length=300)
    correct_option = models.CharField(max_length=2, choices=Choice.choices)
    explanation = models.TextField(blank=True, help_text="Detailed concept explanation shown after quiz submission")
    topic_tag = models.CharField(max_length=100, blank=True, default='', help_text="Skill/topic evaluated by this question")
    recommended_course = models.ForeignKey(
        'courses.Course',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='diagnostic_recommendations',
        help_text="Preparatory course recommended if this diagnostic question is missed",
    )
    marks = models.PositiveIntegerField(default=1)
    order = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"Q{self.order}: {self.question_text[:50]}..."


class QuizAttempt(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='quiz_attempts')
    score = models.PositiveIntegerField(default=0)
    total_marks = models.PositiveIntegerField(default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    passed = models.BooleanField(default=False)
    answers_summary = models.JSONField(default=dict, blank=True)
    attempted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-attempted_at']

    def __str__(self):
        status = "PASSED" if self.passed else "FAILED"
        return f"{self.student.email} - {self.quiz.title}: {self.score}/{self.total_marks} ({status})"


class PracticalProject(models.Model):
    class Domain(models.TextChoices):
        PYTHON = 'PYTHON', 'Python Programming'
        MYSQL = 'MYSQL', 'MySQL & Databases'
        ML = 'ML', 'Machine Learning'
        AI = 'AI', 'Artificial Intelligence'
        DEEP_LEARNING = 'DEEP_LEARNING', 'Deep Learning'
        GENAI = 'GENAI', 'Generative AI'
        AGENTIC_AI = 'AGENTIC_AI', 'Agentic AI Systems'
        LLM = 'LLM', 'Large Language Models'
        CAREER = 'CAREER', 'Career Preparation'
        RESUME = 'RESUME', 'Resume Building'
        SOFT_SKILLS = 'SOFT_SKILLS', 'Soft Skills'
        INTERVIEW = 'INTERVIEW', 'Interview Preparation'

    class Level(models.TextChoices):
        BEGINNER = 'BEGINNER', 'Beginner'
        INTERMEDIATE = 'INTERMEDIATE', 'Intermediate'
        ADVANCED = 'ADVANCED', 'Advanced'
        FINAL = 'FINAL', 'Final Project'

    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='practical_projects')
    domain = models.CharField(max_length=30, choices=Domain.choices, default=Domain.PYTHON)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    title = models.CharField(max_length=200)
    description = models.TextField()
    deliverables = models.TextField(blank=True, help_text="Expected architecture, code, and documentation deliverables")
    due_date = models.DateTimeField(null=True, blank=True)
    release_at = models.DateTimeField(null=True, blank=True)
    release_days_after_enrollment = models.PositiveIntegerField(default=0)
    max_marks = models.PositiveIntegerField(default=100)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_projects'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_domain_display()}] {self.title}"


class ProjectMilestone(models.Model):
    project = models.ForeignKey(PracticalProject, on_delete=models.CASCADE, related_name='milestones')
    order = models.PositiveIntegerField(default=1)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    weight_pct = models.PositiveIntegerField(default=25)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.project.title} - M{self.order}: {self.title}"


class StudentProjectSubmission(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = 'NOT_STARTED', 'Not Started'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        SUBMITTED = 'SUBMITTED', 'Submitted for Review'
        REVISION_REQUESTED = 'REVISION_REQUESTED', 'Revision Requested'
        APPROVED = 'APPROVED', 'Approved & Completed'

    project = models.ForeignKey(PracticalProject, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='project_submissions')
    completed_milestones = models.ManyToManyField(ProjectMilestone, blank=True, related_name='completed_by_submissions')
    github_url = models.URLField(max_length=500, blank=True)
    solution_notes = models.TextField(blank=True)
    artifact_file = models.FileField(upload_to='projects/submissions/', blank=True, null=True)
    completion_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.IN_PROGRESS)
    marks_obtained = models.PositiveIntegerField(null=True, blank=True)
    trainer_feedback = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('project', 'student')
        ordering = ['-updated_at']

    def recalculate_completion(self):
        total = self.project.milestones.count()
        if total == 0:
            self.completion_pct = Decimal('100.00') if (self.github_url or self.solution_notes or self.artifact_file) else Decimal('0.00')
        else:
            done = self.completed_milestones.count()
            self.completion_pct = round(Decimal(str((done / total) * 100)), 2)
        self.save(update_fields=['completion_pct', 'updated_at'])
        return self.completion_pct

    def __str__(self):
        return f"{self.student.email} -> {self.project.title} ({self.completion_pct}%)"


class CodingAssessment(models.Model):
    course = models.ForeignKey('courses.Course', on_delete=models.CASCADE, related_name='coding_assessments')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    time_limit_minutes = models.PositiveIntegerField(default=30)
    randomize_questions = models.BooleanField(default=True)
    questions_to_serve = models.PositiveIntegerField(default=5)
    pass_percentage = models.PositiveIntegerField(default=60)
    is_published = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_coding_assessments'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.course.title} - {self.title} ({self.time_limit_minutes}m)"


class CodingProblem(models.Model):
    class ProblemType(models.TextChoices):
        PYTHON_CODING = 'PYTHON_CODING', 'Python Coding Challenge'
        SQL_QUERY = 'SQL_QUERY', 'SQL Query Problem'
        DEBUGGING = 'DEBUGGING', 'Debugging Exercise'
        OUTPUT_PREDICTION = 'OUTPUT_PREDICTION', 'Output Prediction'
        MCQ = 'MCQ', 'Technical MCQ'
        PROBLEM_SOLVING = 'PROBLEM_SOLVING', 'Practical Problem Solving'

    assessment = models.ForeignKey(CodingAssessment, on_delete=models.CASCADE, related_name='problems')
    order = models.PositiveIntegerField(default=1)
    problem_type = models.CharField(max_length=25, choices=ProblemType.choices, default=ProblemType.PYTHON_CODING)
    title = models.CharField(max_length=200)
    prompt = models.TextField()
    starter_code = models.TextField(blank=True)
    test_cases = models.JSONField(default=list, blank=True)
    options = models.JSONField(default=list, blank=True)
    expected_output = models.TextField(blank=True)
    marks = models.PositiveIntegerField(default=20)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.assessment.title} - {self.title}"


class CodingAssessmentAttempt(models.Model):
    assessment = models.ForeignKey(CodingAssessment, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='coding_attempts')
    question_ids = models.JSONField(default=list, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    auto_submitted = models.BooleanField(default=False)
    is_submitted = models.BooleanField(default=False)
    score = models.PositiveIntegerField(default=0)
    total_marks = models.PositiveIntegerField(default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    passed = models.BooleanField(default=False)
    results_breakdown = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-started_at']

    def __str__(self):
        return f"{self.student.email} - {self.assessment.title}: {self.percentage}%"
