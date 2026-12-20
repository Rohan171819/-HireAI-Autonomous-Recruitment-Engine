# applications/views.py
import json
import base64
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods, require_POST
from django.views.generic import ListView
from django.contrib import messages
from django.http import JsonResponse, HttpResponse, Http404
from django.urls import reverse
from django.contrib.auth import get_user_model
from .models import Application, InterviewSession
from .ai_client import (
    run_pipeline, get_status, download_document,
    list_documents, start_interview, chat_interview, health_check,
)


# ===========================================================================
# Auth guard: every application view checks ownership
# ===========================================================================
def _check_application_owner(application_id, request):
    """Return the Application if request.user owns it, else raise 404."""
    app = get_object_or_404(Application, id=application_id)
    if app.user != request.user:
        raise Http404("Application not found.")
    return app


# ===========================================================================
# Dashboard
# ===========================================================================
class DashboardView(ListView):
    """List the user's Applications."""
    model = Application
    template_name = "applications/dashboard.html"
    context_object_name = "applications"
    ordering = ["-created_at"]

    def get_queryset(self):
        return Application.objects.filter(user=self.request.user)


# ===========================================================================
# New Analysis
# ===========================================================================
@login_required
@require_http_methods(["GET", "POST"])
def new_analysis(request):
    """Handle the JD submission form."""
    from .forms import AnalysisForm

    if request.method == "GET":
        form = AnalysisForm(user=request.user)
        return render(request, "applications/new_analysis.html", {"form": form})

    form = AnalysisForm(user=request.user, data=request.POST, files=request.FILES)
    if not form.is_valid():
        return render(request, "applications/new_analysis.html", {"form": form})

    # Clean inputs
    job_input_type = form.cleaned_data["job_input_type"]
    job_input_content = form.cleaned_data["job_input_content"]

    # Run the pipeline
    try:
        result = run_pipeline(
            user_profile_id=str(request.user.profile.id),
            job_input_type=job_input_type,
            job_input_content=job_input_content,
            job_description_file=form.cleaned_data.get("job_description_file"),
            resume_file=form.cleaned_data.get("resume_file"),
        )
    except Exception as e:
        messages.error(request, f"Failed to start pipeline: {str(e)}")
        return render(request, "applications/new_analysis.html", {"form": form})

    job_id = result.get("job_id")
    if not job_id:
        messages.error(request, "Unexpected response from AI service.")
        return render(request, "applications/new_analysis.html", {"form": form})

    # Save the Application
    application = Application.objects.create(
        user=request.user,
        job_id=job_id,
        status="processing",
        progress=0,
        job_input_type=job_input_type,
        job_input_content=job_input_content,
        job_title="",
        company="",
    )

    # Redirect to progress page
    return redirect("applications:progress", application_id=application.id)


# ===========================================================================
# Live Progress (HTMX polling)
# ===========================================================================
@login_required
@require_http_methods(["GET"])
def progress(request, application_id):
    """HTMX endpoint: poll this every ~2s to get pipeline progress."""
    app = _check_application_owner(application_id, request)

    try:
        status = get_status(app.job_id)
    except Exception as e:
        # AI service down
        return render(request, "applications/progress_failed.html", {"application": app, "error": str(e)})

    app.status = status.get("status", "processing")
    app.progress = status.get("progress", 0)
    if status.get("status") == "completed":
        # Persist result snapshot
        result = status.get("result", {})
        if result:
            app.result_snapshot = result
            # Extract ATS score if present
            match_result = result.get("match_result", {})
            if match_result.get("ats_score") is not None:
                app.ats_score = match_result.get("ats_score")
            app.save(update_fields=["status", "progress", "result_snapshot", "ats_score"])
            # Move to results page
            return redirect("applications:results", application_id=app.id)
    elif status.get("status") == "failed":
        app.save(update_fields=["status", "progress", "error_message"])
        return render(request, "applications/progress_failed.html", {"application": app})

    app.save(update_fields=["status", "progress"])
    return render(request, "applications/progress.html", {"application": app})


# ===========================================================================
# Results page
# ===========================================================================
@login_required
def results(request, application_id):
    """Display the full results page."""
    app = _check_application_owner(application_id, request)

    # If we have a snapshot from a previous run, use it; otherwise try to get from backend
    snapshot = app.result_snapshot

    if not snapshot and app.job_id:
        try:
            status = get_status(app.job_id)
            if status.get("status") == "completed":
                snapshot = status.get("result")
        except Exception:
            pass

    # Build document list for the template
    try:
        docs = list_documents(app.job_id)
    except Exception:
        docs = {"documents": []}

    return render(request, "applications/results.html", {
        "application": app,
        "snapshot": snapshot,
        "documents": docs,
    })


# ===========================================================================
# Document download proxy
# ===========================================================================
@login_required
@require_POST
def download(request, application_id, document_type, format_type, tone=None):
    """Proxy download via Django so auth is enforced."""
    app = _check_application_owner(application_id, request)

    try:
        content = download_document(
            job_id=app.job_id,
            document_type=document_type,
            format_type=format_type,
            tone=tone,
        )
        # Determine filename
        if document_type == "cover_letter":
            tone_title = tone or "formal"
            filename = f"Cover_Letter_{tone_title.title().replace(' ', '')}.pdf"
        elif document_type == "resume":
            filename = "Optimized_Resume.pdf"
        elif document_type == "cold_email":
            filename = "Cold_Email.pdf"
        elif document_type == "linkedin_dm":
            filename = "LinkedIn_DM.pdf"
        else:
            filename = "document.pdf"

        response = HttpResponse(content, content_type="application/octet-stream")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
    except Exception as e:
        messages.error(request, f"Download failed: {str(e)}")
        return redirect("applications:results", application_id=app.id)


# ===========================================================================
# Mock Interview
# ===========================================================================
@login_required
@require_http_methods(["GET"])
def interview_start(request, application_id):
    """Start the mock interview for an application."""
    app = _check_application_owner(application_id, request)

    try:
        result = start_interview(
            user_id=str(request.user.profile.id),
            job_description="",  # We'll use the application's stored info
        )
    except Exception as e:
        messages.error(request, f"Failed to start interview: {str(e)}")
        return redirect("applications:results", application_id=app.id)

    session_id = result.get("session_id")
    first_question = result.get("question")

    # Create or update InterviewSession
    session, created = InterviewSession.objects.get_or_create(
        application=app,
        defaults={"session_id": session_id, "transcript": []},
    )
    if not created:
        session.session_id = session_id
        session.transcript = []
        session.save()

    return render(request, "applications/interview.html", {
        "application": app,
        "session_id": session_id,
        "question": first_question,
    })


@login_required
@require_POST
def interview_chat(request, application_id):
    """Handle a user's answer in the mock interview."""
    app = _check_application_owner(application_id, request)

    answer = request.POST.get("answer", "").strip()
    if not answer:
        return JsonResponse({"error": "No answer provided"}, status=400)

    # Get the session for this application
    try:
        session = InterviewSession.objects.get(application=app)
    except InterviewSession.DoesNotExist:
        session = InterviewSession.objects.create(
            application=app,
            session_id=f"int_{request.user.id}_{application_id}",
            transcript=[],
        )

    try:
        result = chat_interview(session_id=session.session_id, answer=answer)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)

    score = result.get("score", 0)
    critique = result.get("critique", "")
    suggestion = result.get("suggestion", "")
    next_question = result.get("next_question", "")

    # Update transcript
    transcript = list(session.transcript) if session.transcript else []
    transcript.append({"role": "user", "content": answer})
    transcript.append({"role": "recruiter", "content": next_question})
    session.transcript = transcript
    session.save()

    return JsonResponse({
        "score": score,
        "critique": critique,
        "suggestion": suggestion,
        "next_question": next_question,
    })


# ===========================================================================
# Application history/detail (reopen past results)
# ===========================================================================
@login_required
def detail(request, application_id):
    """Reopen a past application's results from result_snapshot."""
    app = _check_application_owner(application_id, request)

    # Use the stored snapshot; if missing, try backend
    snapshot = app.result_snapshot
    if not snapshot and app.job_id:
        try:
            status = get_status(app.job_id)
            if status.get("status") == "completed":
                snapshot = status.get("result")
        except Exception:
            pass

    if not snapshot:
        messages.info(request, "No results available for this application.")
        return redirect("applications:dashboard")

    # Build document list
    try:
        docs = list_documents(app.job_id)
    except Exception:
        docs = {"documents": []}

    return render(request, "applications/detail.html", {
        "application": app,
        "snapshot": snapshot,
        "documents": docs,
    })