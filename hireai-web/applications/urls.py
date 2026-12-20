# applications/urls.py
from django.urls import path
from . import views

app_name = "applications"

urlpatterns = [
    # Dashboard
    path(
        "",
        views.DashboardView.as_view(),
        name="dashboard",
    ),
    # New Analysis
    path(
        "new/",
        views.new_analysis,
        name="new_analysis",
    ),
    # Progress (HTMX polling)
    path(
        "<application_id>/progress/",
        views.progress,
        name="progress",
    ),
    # Results
    path(
        "results/<application_id>/",
        views.results,
        name="results",
    ),
    # Download proxy
    path(
        "download/<document_type>/<format_type>/",
        views.download,
        name="download",
    ),
    # Mock Interview start
    path(
        "interview/start/<application_id>/",
        views.interview_start,
        name="interview_start",
    ),
    # Mock Interview chat
    path(
        "interview/chat/",
        views.interview_chat,
        name="interview_chat",
    ),
    # Detail / reopen past results
    path(
        "<application_id>/",
        views.detail,
        name="detail",
    ),
]