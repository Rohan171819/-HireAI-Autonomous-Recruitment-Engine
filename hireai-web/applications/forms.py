# applications/forms.py
from django import forms
from .models import Application


class AnalysisForm(forms.Form):
    """Form for submitting a new AI analysis."""
    JOB_INPUT_CHOICES = [
        ("text", "Paste Job Description Text"),
        ("url", "Enter Job Description URL"),
        ("pdf", "Upload Job Description PDF"),
    ]

    job_input_type = forms.ChoiceField(choices=JOB_INPUT_CHOICES, label="Job Input Type")
    job_input_content = forms.CharField(widget=forms.Textarea, label="Job Description", required=False)
    job_description_file = forms.FileField(label="Job Description PDF", required=False)
    resume_file = forms.FileField(label="Resume PDF", required=False)

    def __init__(self, user=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean(self):
        cleaned_data = super().clean()
        job_input_type = cleaned_data.get("job_input_type")
        job_input_content = cleaned_data.get("job_input_content")
        job_description_file = cleaned_data.get("job_description_file")

        # At least one input must be provided
        if not job_input_content and not job_description_file:
            self.add_error(None, "Please provide job description text, a URL, or upload a PDF.")
        elif job_input_type == "url" and not job_input_content:
            self.add_error("job_input_content", "Please enter a job description URL.")

        return cleaned_data