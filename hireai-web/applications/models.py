# applications/models.py
from django.db import models
from django.conf import settings
from accounts.models import UserProfile, Application


class InterviewSession(models.Model):
    """Mock interview session state (in-memory on backend, cached locally)."""
    application = models.OneToOneField(
        Application, on_delete=models.CASCADE, related_name="interview_session"
    )
    session_id = models.CharField(max_length=255, unique=True)
    transcript = models.JSONField(default=list)  # [{"role": "recruiter", "content": "..."}, {"role": "user", "content": "..."}]
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Interview Session"
        verbose_name_plural = "Interview Sessions"

    def __str__(self):
        return f"Interview {self.session_id} — {self.application.job_title}"