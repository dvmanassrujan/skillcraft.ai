import uuid
from django.conf import settings
from django.db import models


class ContactInquiry(models.Model):
    class LeadStatus(models.TextChoices):
        NEW = 'NEW', 'New Lead'
        CONTACTED = 'CONTACTED', 'Contacted'
        COUNSELED = 'COUNSELED', 'Counseled'
        DEMO_SCHEDULED = 'DEMO_SCHEDULED', 'Demo Scheduled'
        ENROLLED = 'ENROLLED', 'Enrolled'
        CLOSED = 'CLOSED', 'Closed / Not Interested'

    name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    subject = models.CharField(max_length=200)
    message = models.TextField()
    lead_status = models.CharField(max_length=24, choices=LeadStatus.choices, default=LeadStatus.NEW, db_index=True)
    interested_course = models.ForeignKey(
        'courses.Course', on_delete=models.SET_NULL, null=True, blank=True, related_name='enquiries'
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_enquiries'
    )
    next_follow_up_at = models.DateTimeField(null=True, blank=True)
    counselor_notes = models.TextField(blank=True, default='')
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'Contact Inquiries'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.email}) - {self.subject}"


class FAQItem(models.Model):
    category = models.CharField(max_length=100, default='General')
    question = models.CharField(max_length=300)
    answer = models.TextField()
    order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'FAQ Item'
        verbose_name_plural = 'FAQ Items'
        ordering = ['order', 'id']

    def __str__(self):
        return self.question


def default_trainer_experience():
    return [
        {
            'company': 'Transvision Software & Data Solutions, Bengaluru',
            'role': 'Jr. Software Developer | AI/ML Developer',
            'period': 'MAR 2023 – DEC 2025',
            'highlights': [
                'Developed modular Python-based AI/ML applications using LangChain, OpenAI Agents, and multi-agent frameworks, focusing on application architecture, workflow orchestration, and service integration.',
                'Mentored interns in Python development, API integration, application logic, prompt engineering, and implementing intelligent multi-agent workflows.',
            ],
        },
        {
            'company': 'Techriod Solution (Client: Hardwin Software), Bengaluru',
            'role': 'AI/ML Developer',
            'period': 'MAR 2026 – SEP 2026',
            'highlights': [
                'Contributed to Python-based application development, backend logic implementation, and REST API integration to support client project requirements.',
                'Assisted in application testing, debugging, input validation, exception handling, and performance improvements to enhance backend application reliability and maintainability.',
            ],
        },
    ]


def default_trainer_education():
    return {
        'institution': 'MS Ramaiah University of Applied Sciences',
        'degree': 'Bachelor of Technology in Computer Science Engineering',
        'period': 'AUG 2018 – JUN 2022',
        'cgpa': '7.17 / 10 (4-year program)',
        'coursework': (
            'Data Structures & Algorithms, Discrete Mathematics, Computer Organization, Operating Systems, '
            'Database Management Systems, Computer Networks, Software Engineering, Theory of Computation, '
            'Compiler Design, Artificial Intelligence, Machine Learning, Data Mining, Web Technologies, '
            'Cloud Computing, Big Data Analytics'
        ),
    }


def default_trainer_skills():
    return [
        {'category': 'Programming', 'items': 'Python, Java, SQL'},
        {'category': 'Backend', 'items': 'Django, Django REST Framework (DRF), FastAPI, REST API Development & Integration'},
        {'category': 'Databases & Caching', 'items': 'PostgreSQL, MySQL, SQL Queries, Redis, Caching Mechanisms'},
        {'category': 'Async & Integrations', 'items': 'Celery, Background Tasks, Task Queues, Third-Party APIs, Insurance Provider & Payment Gateway Integrations'},
        {'category': 'AI / ML', 'items': 'Machine Learning, Deep Learning, NLP, Predictive Analytics'},
        {'category': 'Generative & Agentic AI', 'items': 'LLMs, LangChain, LangGraph, RAG, Prompt Engineering, Multi-Agent Systems, Ollama'},
        {'category': 'Cloud & DevOps', 'items': 'Microsoft Azure, Docker, Kubernetes, CI/CD'},
        {'category': 'Tools & Platforms', 'items': 'Git, GitHub, MLflow, Streamlit, Gradio, Azure AI Foundry, Azure AI Search'},
    ]


def default_trainer_projects():
    return [
        {
            'title': 'Global Weather Dashboard',
            'period': 'MAR 2023 – DEC 2025',
            'stack': 'Python, Django, DRF, PostgreSQL, Redis, Celery',
            'bullets': [
                'Designed a Python-based backend architecture using Django to manage meteorological, geographical, historical, and forecasting data.',
                'Developed RESTful APIs using DRF, integrated Redis caching and Celery workers for scheduled collection, and built anomaly/forecasting processing workflows.',
            ],
        },
        {
            'title': 'AI Student Study Multi Assistant',
            'period': 'DEC 2025 – JAN 2026',
            'stack': 'Python, Django, DRF, PostgreSQL, Redis, Celery',
            'bullets': [
                'Built modular Django backend architecture and DRF APIs for student accounts, study schedules, quizzes, examinations, flashcards, and progress tracking.',
                'Integrated Redis caching and Celery task queues for scheduled study reminders and notification processing.',
            ],
        },
        {
            'title': 'Azure Enterprise Knowledge Intelligence Platform',
            'period': 'MAR 2026 – JUL 2026',
            'stack': 'Agentic AI, RAG, Azure AI Search, Microsoft Entra ID, FastAPI, Streamlit, Docker',
            'bullets': [
                'Developed an Agentic AI enterprise knowledge platform with hybrid search RAG, Azure OCR document extraction, and source-grounded responses with citations.',
                'Designed multi-agent workflows with Entra ID RBAC, Azure Key Vault security, FastAPI backend, and Streamlit dashboard.',
            ],
        },
        {
            'title': 'AI-Powered Customer Support Intelligence and Resolution Assistant',
            'period': 'AUG 2026 – SEP 2026',
            'stack': 'LLMs, RAG, Vector Search, FastAPI, Streamlit, SQL',
            'bullets': [
                'Built an AI support assistant using RAG pipelines and semantic vector search over troubleshooting guides and FAQs.',
                'Integrated FastAPI endpoints, automated query classification/routing, response verification, and SQL query-history analytics.',
            ],
        },
    ]


class SiteConfiguration(models.Model):
    """
    Admin-editable Institute, Trainer Resume, and Contact settings.
    Stores only verified institute and trainer facts; optional fields can be updated in Admin Dashboard.
    """
    institute_name = models.CharField(max_length=150, default='SkillCraft AI')
    institute_tagline = models.CharField(
        max_length=255,
        default='Master Technical & Agentic AI Engineering'
    )
    institute_address = models.TextField(
        default=(
            "Upstairs, Chilukur Cellulars,\n"
            "Opposite Lakshmi Narasimha Swamy Temple,\n"
            "Kalamma Street,\n"
            "Ballari – 583101, Karnataka, India."
        )
    )
    google_maps_url = models.URLField(
        max_length=500,
        default='https://www.google.com/maps/search/?api=1&query=Chilukur+Cellulars+Kalamma+Street+Ballari+583101+Karnataka+India'
    )
    google_maps_embed_url = models.URLField(
        max_length=500,
        default='https://maps.google.com/maps?q=Kalamma+Street,+Ballari,+Karnataka+583101,+India&t=&z=16&ie=UTF8&iwloc=&output=embed'
    )
    official_email = models.EmailField(default='SkillCraftAIHub@gmail.com')
    support_email = models.EmailField(default='SkillCraftAIHub2026@gmail.com')
    phone_number = models.CharField(max_length=30, default='+91 6363023483')
    whatsapp_number = models.CharField(max_length=20, default='916363023483')

    # Verified Trainer Profile Fields (editable in Admin Dashboard)
    trainer_name = models.CharField(max_length=150, default='Chilukur Vishnu Nandan')
    trainer_title = models.CharField(max_length=200, default='Founder, CEO & Trainer | AI/ML & Software Developer')
    trainer_location = models.CharField(max_length=150, default='Ballari, Karnataka')
    trainer_summary = models.TextField(
        default=(
            "Python-focused Software Developer experienced in developing AI-powered applications, backend workflows, "
            "and REST API integrations. Skilled in Python, Django, FastAPI, SQL, PostgreSQL, Redis, Celery, "
            "Machine Learning, Deep Learning, LLMs, LangChain, LangGraph, RAG, and Multi-Agent Systems."
        )
    )
    trainer_mentoring_experience = models.TextField(
        default=(
            "Mentored interns at Transvision Software & Data Solutions in Python development, API integration, "
            "application logic, prompt engineering, and implementing intelligent multi-agent workflows."
        )
    )
    trainer_experience = models.JSONField(default=default_trainer_experience)
    trainer_education = models.JSONField(default=default_trainer_education)
    trainer_skills = models.JSONField(default=default_trainer_skills)
    trainer_projects = models.JSONField(default=default_trainer_projects)

    # Optional Trainer Credentials (Admin-editable, blank unless verified/provided)
    trainer_certifications = models.TextField(blank=True, default='')
    trainer_internships = models.TextField(blank=True, default='')
    trainer_hackathons = models.TextField(blank=True, default='')
    trainer_achievements = models.TextField(blank=True, default='')
    trainer_linkedin_url = models.URLField(blank=True, default='')
    trainer_github_url = models.URLField(blank=True, default='')
    trainer_portfolio_url = models.URLField(blank=True, default='')
    instagram_url = models.URLField(
        max_length=500,
        blank=True,
        default='https://www.instagram.com/skillcraftaihub?evlk=MWlldXgyb3V6ZGFmcQ%3D%3D&utm_source=qr',
    )
    youtube_url = models.URLField(
        max_length=500,
        blank=True,
        default='https://www.youtube.com/@vishnunandan2870',
    )
    facebook_url = models.URLField(
        max_length=500,
        blank=True,
        default='',
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Institute & Trainer Configuration'
        verbose_name_plural = 'Institute & Trainer Configuration'

    def __str__(self):
        return f"{self.institute_name} Configuration ({self.trainer_name})"

    @property
    def whatsapp_url(self):
        digits = ''.join(ch for ch in (self.whatsapp_number or '') if ch.isdigit())
        return f"https://wa.me/{digits}" if digits else ""

    @classmethod
    def get_solo(cls):
        obj = cls.objects.first()
        if obj is None:
            obj = cls.objects.create()
        return obj


class Notification(models.Model):
    class Category(models.TextChoices):
        COURSE = 'COURSE', 'New Course & Content'
        LIVE_CLASS = 'LIVE_CLASS', 'Live Class'
        ASSIGNMENT = 'ASSIGNMENT', 'Assignment & Project'
        DEADLINE = 'DEADLINE', 'Upcoming Deadline'
        QUIZ = 'QUIZ', 'Quiz & Assessment'
        PAYMENT = 'PAYMENT', 'Payment Receipt'
        CERTIFICATE = 'CERTIFICATE', 'Certificate'
        MOCK_INTERVIEW = 'MOCK_INTERVIEW', 'Mock Interview'
        JOB = 'JOB', 'Job & Application Update'
        SUPPORT = 'SUPPORT', 'Support & System'
        ANNOUNCEMENT = 'ANNOUNCEMENT', 'Announcement'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    category = models.CharField(max_length=25, choices=Category.choices, default=Category.ANNOUNCEMENT)
    title = models.CharField(max_length=200)
    message = models.TextField()
    action_url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False)
    email_sent = models.BooleanField(default=False)
    email_error = models.TextField(blank=True, default='')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='dispatched_notifications'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read']),
            models.Index(fields=['category']),
        ]

    def __str__(self):
        return f"[{self.category}] {self.user.email}: {self.title}"


class SupportTicket(models.Model):
    class Category(models.TextChoices):
        LOGIN = 'LOGIN', 'Login & Account Access'
        PAYMENT = 'PAYMENT', 'Payment & Receipts'
        COURSE_ACCESS = 'COURSE_ACCESS', 'Course Enrollment & Access'
        VIDEO_PLAYBACK = 'VIDEO_PLAYBACK', 'Video Playback'
        CERTIFICATE = 'CERTIFICATE', 'Certificate Issue'
        ASSIGNMENT = 'ASSIGNMENT', 'Assignment & Project Query'
        TECHNICAL = 'TECHNICAL', 'Technical / Coding Platform Issue'
        OTHER = 'OTHER', 'Other Support Request'

    class Priority(models.TextChoices):
        LOW = 'LOW', 'Low'
        MEDIUM = 'MEDIUM', 'Medium'
        HIGH = 'HIGH', 'High'
        URGENT = 'URGENT', 'Urgent'

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Open'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        AWAITING_STUDENT = 'AWAITING_STUDENT', 'Awaiting Student'
        RESOLVED = 'RESOLVED', 'Resolved'
        CLOSED = 'CLOSED', 'Closed'

    ticket_id = models.CharField(max_length=24, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_tickets')
    course = models.ForeignKey('courses.Course', on_delete=models.SET_NULL, null=True, blank=True, related_name='support_tickets')
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.TECHNICAL)
    priority = models.CharField(max_length=15, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    subject = models.CharField(max_length=200)
    description = models.TextField()
    attachment = models.FileField(upload_to='support_tickets/', blank=True, null=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_support_tickets'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def save(self, *args, **kwargs):
        if not self.ticket_id:
            self.ticket_id = f"TKT-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.ticket_id} - {self.subject} ({self.get_status_display()})"


class SupportTicketReply(models.Model):
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name='replies')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_replies')
    message = models.TextField()
    attachment = models.FileField(upload_to='support_tickets/replies/', blank=True, null=True)
    is_staff_reply = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"Reply on {self.ticket.ticket_id} by {self.author.email}"


class AutomationEventLog(models.Model):
    class Status(models.TextChoices):
        SENT = 'SENT', 'Sent'
        FAILED = 'FAILED', 'Failed'
        SKIPPED = 'SKIPPED', 'Skipped (Not Configured)'

    event_type = models.CharField(max_length=80, db_index=True)
    idempotency_key = models.CharField(max_length=120, unique=True)
    payload = models.JSONField(default=dict, blank=True)
    target_url = models.CharField(max_length=255, blank=True, default='')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SKIPPED, db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    response_code = models.PositiveIntegerField(null=True, blank=True)
    last_error = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event_type', 'status', 'created_at'], name='core_automa_event_t_6263ac_idx'),
        ]

    def __str__(self):
        return f"{self.event_type} [{self.status}] ({self.idempotency_key})"


class DatabaseBackupRecord(models.Model):
    engine = models.CharField(max_length=40, db_index=True)
    file_path = models.CharField(max_length=400)
    file_size_bytes = models.BigIntegerField(default=0)
    sha256_checksum = models.CharField(max_length=64, blank=True, default='')
    verified = models.BooleanField(default=False, db_index=True)
    notes = models.TextField(blank=True, default='')
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='triggered_backups'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Backup {self.engine} ({self.created_at:%Y-%m-%d %H:%M})"


class SecurityAuditLog(models.Model):
    class Status(models.TextChoices):
        SUCCESS = 'SUCCESS', 'Success'
        DENIED = 'DENIED', 'Denied'
        FAILED = 'FAILED', 'Failed'

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='security_audit_logs'
    )
    actor_email = models.CharField(max_length=255, blank=True, default='', db_index=True)
    action = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=80, blank=True, default='')
    target_id = models.CharField(max_length=100, blank=True, default='')
    ip_address = models.CharField(max_length=64, blank=True, default='')
    metadata = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUCCESS, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['action', 'status', 'created_at'], name='core_securi_action_f1e30a_idx'),
        ]

    def __str__(self):
        return f"[{self.status}] {self.action} by {self.actor_email or 'anonymous'}"


class BlogPost(models.Model):
    """Educational articles supporting technical authority, SEO, and internal course linking."""
    title = models.CharField(max_length=220)
    slug = models.SlugField(max_length=240, unique=True, db_index=True)
    category = models.CharField(max_length=100, default='AI & Software Engineering')
    summary = models.CharField(max_length=320)
    content = models.TextField(
        help_text="Plain-text sections using '## Heading', '### Subheading', and '- bullet' lines."
    )
    meta_description = models.CharField(max_length=165, blank=True, default='')
    keywords = models.CharField(max_length=300, blank=True, default='')
    related_course = models.ForeignKey(
        'courses.Course',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='blog_articles',
    )
    author_name = models.CharField(max_length=150, default='SkillCraftAIHub Editorial Team')
    is_author_verified = models.BooleanField(
        default=False,
        help_text="Enable only after C. Vishnu Nandan has reviewed or authored this article.",
    )
    is_published = models.BooleanField(default=True, db_index=True)
    published_at = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-published_at', '-created_at']

    def __str__(self):
        return self.title

    @property
    def display_author(self):
        if self.is_author_verified:
            return 'C. Vishnu Nandan'
        return self.author_name or 'SkillCraftAIHub Editorial Team'
