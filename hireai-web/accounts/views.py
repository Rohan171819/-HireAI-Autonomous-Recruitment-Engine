# accounts/views.py
import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib import messages
from django.views import View
from django.views.generic.edit import CreateView
from django.urls import reverse_lazy
from allauth.account.forms import SignupForm
from allauth.account.views import SignupView as AllauthSignupView
from .models import UserProfile


class SignupView(AllauthSignupView):
    """Signup view that auto-creates UserProfile on signup."""
    template_name = "accounts/signup.html"

    def form_valid(self, form):
        # Call parent to login the user and save
        response = super().form_valid(form)
        # Auto-create UserProfile with data from the form
        UserProfile.objects.get_or_create(
            user=self.request.user,
            defaults={
                "full_name": form.cleaned_data.get("full_name", ""),
                "headline": "Job Seeker",
                "skills": [],
            },
        )
        # Ensure login
        login(self.request, self.request.user)
        return response


def home_view(request):
    """Landing page — redirect authenticated users to dashboard."""
    if request.user.is_authenticated:
        return redirect("applications:dashboard")
    return render(request, "core/landing.html")


def about_view(request):
    """Simple about page."""
    return render(request, "core/about.html")