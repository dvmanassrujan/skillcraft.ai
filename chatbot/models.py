import uuid
from django.db import models
from django.conf import settings


class ChatConversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='chat_conversations'
    )
    session_id = models.CharField(max_length=100, unique=True, db_index=True)
    title = models.CharField(max_length=200, default='New Conversation')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        user_label = self.user.email if self.user else f"Guest ({self.session_id[:8]})"
        return f"Chat: {user_label} - {self.title}"


class ChatMessage(models.Model):
    class Sender(models.TextChoices):
        USER = 'USER', 'User'
        ASSISTANT = 'ASSISTANT', 'AI Mentor'
        SYSTEM = 'SYSTEM', 'System'

    conversation = models.ForeignKey(ChatConversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.CharField(max_length=20, choices=Sender.choices)
    content = models.TextField()
    sources_used = models.JSONField(default=list, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f"{self.sender}: {self.content[:40]}..."


class KnowledgeDocument(models.Model):
    class Category(models.TextChoices):
        COURSE = 'COURSE', 'Course Details'
        SYLLABUS = 'SYLLABUS', 'Curriculum & Modules'
        TRAINER = 'TRAINER', 'Trainer Profiles'
        POLICY = 'POLICY', 'Platform Policy & Pricing'
        FAQ = 'FAQ', 'Frequently Asked Questions'

    title = models.CharField(max_length=255)
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.COURSE)
    content = models.TextField()
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['category', 'title']

    def __str__(self):
        return f"[{self.category}] {self.title}"
