# core/views.py
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required


def home_view(request):
    """Landing page — redirect authenticated users to dashboard."""
    if request.user.is_authenticated:
        return redirect("applications:dashboard")
    return render(request, "core/landing.html")


def about_view(request):
    """Simple about page."""
    return render(request, "core/about.html")


@login_required
def dashboard_redirect(request):
    """Redirect to applications dashboard."""
    return redirect("applications:dashboard")