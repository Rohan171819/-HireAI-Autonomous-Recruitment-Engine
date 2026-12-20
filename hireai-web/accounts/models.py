# accounts/models.py
import uuid
from django.db import models
from django.conf import settings


class UserProfile(models.Model):
    """One-to-one profile for Django User. The `id` (UUID) is sent to the AI service as `user_profile_id`."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=255, blank=True)
    headline = models.CharField(max_length=255, default="Job Seeker")
    skills = models.JSONField(default=list, blank=True)  # stored as JSON list
    resume_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.full_name or self.user.email} — {self.headline}"


class Application(models.Model):
    """One application / pipeline run per user."""
    STATUS_CHOICES = [
        ("processing", "Processing"),
        ("completed", "Completed"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="applications")
    job_id = models.CharField(max_length=36, db_index=True)  # AI service job UUID
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="processing")
    progress = models.IntegerField(default=0)  # 0-100
    ats_score = models.IntegerField(null=True, blank=True)
    job_input_type = models.CharField(max_length=10, choices=[("url", "URL"), ("pdf", "PDF"), ("text", "Text")], default="text")
    job_input_content = models.TextField()  # stored raw JD text/URL
    job_title = models.CharField(max_length=255, blank=True)
    company = models.CharField(max_length=255, blank=True)
    result_snapshot = models.JSONField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "job_id"]),
        ]

    def __str__(self):
        return f"Application {self.id} — {self.job_title} at {self.company} ({self.status})"