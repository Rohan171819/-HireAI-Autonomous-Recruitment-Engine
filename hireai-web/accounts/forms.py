# accounts/forms.py
from django import forms
from allauth.account.forms import SignupForm


class CustomSignupForm(SignupForm):
    """Extends allauth SignupForm with email, full_name, and headline fields."""
    # allauth handles email field; we add full_name and headline

    def save(self, request):
        """Save the extra fields to the UserProfile."""
        user = super().save(request)
        # Persist extra fields to the UserProfile
        profile, created = user.profile.get_or_create()
        profile.full_name = self.cleaned_data.get("full_name", "")
        profile.headline = self.cleaned_data.get("headline", "Job Seeker")
        profile.skills = []
        profile.save()
        return user