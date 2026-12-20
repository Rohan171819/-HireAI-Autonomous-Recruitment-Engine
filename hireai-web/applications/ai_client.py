# applications/ai_client.py
import json
import os
import time
import base64
from typing import Any, Dict, Optional, List
from uuid import UUID

import httpx
from django.conf import settings

AI_MOCK = os.environ.get("AI_MOCK", "0") == "1"
AI_SERVICE_URL = os.environ.get("AI_SERVICE_URL", "http://localhost:8000")


# ===========================================================================
# Helper: build multipart form data for /v1/pipeline/run
# ===========================================================================
def _build_run_payload(
    user_profile_id: str,
    job_input_type: str,
    job_input_content: str,
    job_description_file: Optional[Any] = None,
    resume_file: Optional[Any] = None,
) -> tuple[dict, dict]:
    """Return (data dict, files dict) for httpx .post(..., data=, files=)."""
    files = {}
    data = {
        "user_profile_id": (None, str(user_profile_id)),
        "job_input_type": (None, job_input_type),
        "job_input_content": (None, job_input_content),
    }
    if job_description_file is not None:
        files["job_description_file"] = job_description_file
    if resume_file is not None:
        files["resume_file"] = resume_file
    return data, files


# ===========================================================================
# Real client
# ===========================================================================
class AIClientReal:
    def __init__(self):
        self.timeouts = {"connect": 5.0, "read": 30.0}
        self._client = httpx.Client(timeout=self.timeouts)

    # ---- /v1/pipeline/run ----
    def run_pipeline(
        self,
        user_profile_id: str,
        job_input_type: str,
        job_input_content: str,
        job_description_file: Optional[Any] = None,
        resume_file: Optional[Any] = None,
    ) -> dict:
        """POST /v1/pipeline/run (multipart/form-data).
        Returns {job_id, status}.
        """
        data, files = _build_run_payload(
            user_profile_id, job_input_type, job_input_content,
            job_description_file, resume_file,
        )
        resp = self._client.post(
            f"{AI_SERVICE_URL}/v1/pipeline/run",
            data=data,
            files=files,
        )
        resp.raise_for_status()
        return resp.json()

    # ---- /v1/pipeline/status/{job_id} ----
    def get_status(self, job_id: str) -> dict:
        """GET /v1/pipeline/status/{job_id}.
        Returns {status, progress, result}.
        """
        resp = self._client.get(f"{AI_SERVICE_URL}/v1/pipeline/status/{job_id}")
        resp.raise_for_status()
        return resp.json()

    # ---- /v1/pipeline/download ----
    def download_document(
        self,
        job_id: str,
        document_type: str,
        format_type: str,
        tone: Optional[str] = None,
    ) -> bytes:
        """POST /v1/pipeline/download (application/json).
        Returns binary file content.
        """
        body = json.dumps({
            "job_id": job_id,
            "document_type": document_type,
            "format": format_type,
            "tone": tone,
        }).encode()
        resp = self._client.post(
            f"{AI_SERVICE_URL}/v1/pipeline/download",
            content=body,
            headers={"Content-Type": "application/json"},
        )
        resp.raise_for_status()
        return resp.content

    # ---- /v1/pipeline/{job_id}/documents ----
    def list_documents(self, job_id: str) -> dict:
        """GET /v1/pipeline/{job_id}/documents"""
        resp = self._client.get(f"{AI_SERVICE_URL}/v1/pipeline/{job_id}/documents")
        resp.raise_for_status()
        return resp.json()

    # ---- /v1/interview/start ----
    def start_interview(self, user_id: str, job_description: str) -> dict:
        """POST /v1/interview/start with query params."""
        resp = self._client.post(
            f"{AI_SERVICE_URL}/v1/interview/start",
            params={"user_id": user_id, "job_description": job_description},
        )
        resp.raise_for_status()
        return resp.json()

    # ---- /v1/interview/chat ----
    def chat_interview(self, session_id: str, answer: str) -> dict:
        """POST /v1/interview/chat with query params."""
        resp = self._client.post(
            f"{AI_SERVICE_URL}/v1/interview/chat",
            params={"session_id": session_id, "answer": answer},
        )
        resp.raise_for_status()
        return resp.json()

    # ---- /health ----
    def health_check(self) -> dict:
        """GET /health"""
        resp = self._client.get(f"{AI_SERVICE_URL}/health")
        resp.raise_for_status()
        return resp.json()


# ===========================================================================
# Mock client (realistic fake data for UI development without backend)
# ===========================================================================
class AIClientMock:
    def __init__(self, user_profile_id: str):
        self.user_profile_id = user_profile_id
        # Simulate a short pipeline: 6 stages, each ~3s, total ~18-20s
        self.stages = [
            {"stage": "ingested", "progress": 20},
            {"stage": "profile_analyzed", "progress": 40},
            {"stage": "skills_matched", "progress": 60},
            {"stage": "documents_generated", "progress": 80},
            {"stage": "validated", "progress": 90},
            {"stage": "completed", "progress": 100},
        ]
        self.phase = 0
        self.start_time = time.time()
        self._cached_status: Optional[dict] = None

    def _advance_phase(self) -> Optional[dict]:
        """Advance to the next stage and return its status dict, or None when complete."""
        if self.phase >= len(self.stages):
            return None
        stage_progress = self.stages[self.phase]["progress"]
        self.phase += 1
        return {"status": "processing", "progress": stage_progress, "result": None}

    # ---- /v1/pipeline/run ----
    def run_pipeline(self, user_profile_id, job_input_type, job_input_content,  # noqa: U100
                     job_description_file=None, resume_file=None) -> dict:
        """Always return immediately with processing; the progress poll will advance stages."""
        import uuid
        return {"job_id": str(uuid.uuid4()), "status": "processing"}

    # ---- /v1/pipeline/status/{job_id} ----
    def get_status(self, job_id: str) -> dict:
        """Return intermediate stage status until completed, then full PipelineState."""
        # If we already returned the completed result, reuse it
        if self._cached_status and self._cached_status.get("status") == "completed":
            return self._cached_status

        elapsed = time.time() - self.start_time
        # Advance through stages; each call moves one stage forward
        status = self._advance_phase()

        if status is None:
            # All stages done — build and cache the full result
            result = self._make_mock_result(job_id)
            self._cached_status = result
            return result

        return status

    def _make_mock_result(self, job_id: str) -> dict:
        """Build a realistic fake PipelineState."""
        skills = ["Python", "FastAPI", "PostgreSQL", "Docker", "Git", "JavaScript"]
        matched = ["Python", "Docker"]
        missing = ["Kubernetes", "AWS"]

        cover_letters = {
            "formal": "Dear Hiring Manager,\n\nI am writing to express my strong interest in the Senior Python Developer position at Tech Innovations Inc.\n\nWith over 3 years of experience in building scalable backend services using Python and FastAPI, I have successfully delivered multiple microservice architectures deployed with Docker. My expertise with PostgreSQL includes optimizing queries, implementing connection pooling, and ensuring data integrity through robust migrations.\n\nI am particularly drawn to this opportunity because of the company's innovative approach to AI-powered solutions. My experience with Docker and PostgreSQL aligns perfectly with your tech stack, and I am confident I can contribute to your team's success.\n\nThank you for considering my application.\n\nSincerely,\nAlex Johnson",
            "confident": "I'm the ideal candidate for the Senior Python Developer role at Tech Innovations Inc.\n\nMy 3+ years of building scalable backend services with Python and FastAPI, combined with deep PostgreSQL and Docker experience, make me the perfect fit. I've delivered production microservices that handle high-throughput workloads and I'm ready to bring that same results-driven approach to your team.\n\nHire me and you'll get a developer who writes clean, efficient code, optimizes database performance, and ships containers reliably.\n\nAlex Johnson",
            "conversational": "Hey! 👋 I'm excited to apply for the Senior Python Developer role at Tech Innovations Inc.\n\nHonestly? I've been using Python and FastAPI for years, and Docker + PostgreSQL is my bread and butter. I've built and deployed multiple microservices that are running in production today. The match score of 87% makes total sense — my Python, FastAPI, and PostgreSQL skills are exactly what they're looking for. \n\nI'm passionate about writing code that's not just functional but actually maintainable. And I love Docker — there's something satisfying about a container that just works. \n\nAnyways, I'd love the chance to chat and see if we're a good fit! Alex :)",
        }

        return {
            "job_description": {
                "title": "Senior Python Developer",
                "company": "Tech Innovations Inc.",
                "location": "San Francisco, CA",
                "requirements": ["Python", "FastAPI", "PostgreSQL", "Docker"],
                "skills": matched + missing,
                "description": "We are looking for an experienced Python developer to build and scale our backend services. The ideal candidate will have strong expertise in Python, FastAPI, and PostgreSQL, along with experience deploying with Docker.",
            },
            "user_profile": {
                "full_name": "Alex Johnson",
                "email": "alex@example.com",
                "skills": skills,
                "experience": [{"role": "Software Engineer", "company": "StartUp XYZ", "duration": "2022-2024", "description": "Built microservices with Python/FastAPI and deployed with Docker."}],
                "projects": [{"name": "AI Chatbot", "description": "NLP-powered chatbot for customer support.", "tech_stack": ["Python", "FastAPI"]}],
                "education": [{"degree": "MSc", "institution": "Tech University", "year": "2022"}],
                "keywords": ["Python", "FastAPI", "PostgreSQL", "Docker"],
            },
            "match_result": {
                "ats_score": 87,
                "matched_skills": matched,
                "missing_skills": missing,
                "gap_analysis": "Missing Kubernetes and AWS experience are common gaps for this role. Consider cloud courses.",
                "course_suggestions": ["Kubernetes Certified Administrator (CKA)", "AWS Solutions Architect"],
            },
            "documents": {
                "cover_letters": cover_letters,
                "resume_optimized": base64.b64encode(b"optimized_resume_content").decode(),
                "cold_email": "Hi recruiter! I'm Alex Johnson, a Python developer with 3 years of experience building APIs with FastAPI and deploying with Docker. I'd love to chat about the Senior Python Developer role at Tech Innovations Inc. - my skills in Python, FastAPI, and PostgreSQL match 87% of your requirements. Would love to connect!",
                "linkedin_dm": "Hi [Name], I'm Alex Johnson, a Python developer with expertise in FastAPI, PostgreSQL, and Docker. I saw your posting for a Senior Python Developer and my skills match 87% of your requirements (Python, FastAPI, PostgreSQL). Would love to connect and chat more!",
            },
            "qa_result": {
                "quality_score": 0.92,
                "suggestions": ["Fix minor grammar issue in 3rd paragraph.", "Add more quantifiable results with metrics."],
                "status": "pass",
            },
            "post_apply_intel": {
                "interview_prep": [
                    {"category": "behavioral", "question": "Tell me about a challenging project you've worked on.", "ideal_answer": "I once rebuilt our deployment pipeline using Docker and FastAPI, reducing deployment time from 30 minutes to 2 minutes. The key was implementing blue-green deployments with PostgreSQL migrations handled carefully. It was a challenging but rewarding process that taught me a lot about reliable CI/CD.", "personalized_tip": "Highlight your FastAPI experience and how you used Docker to solve deployment challenges."},
                    {"category": "technical", "question": "How do you optimize PostgreSQL queries?", "ideal_answer": "I focus on proper indexing, using EXPLAIN to understand query plans, optimizing joins, and implementing connection pooling with libraries like SQLAlchemy or Psycopg2. I also make sure to avoid N+1 query problems and regularly analyze slow queries from logs.", "personalized_tip": "Mention indexing and connection pooling based on your FastAPI + PostgreSQL experience."},
                ],
                "follow_up_sequence": [
                    {"day": 0, "subject": "Thank you for the opportunity", "body": "Thank you for the interview opportunity yesterday! I really enjoyed learning more about the team's approach to scaling backend services. The chance to work with FastAPI and PostgreSQL sounds especially exciting. I'm confident my experience building microservices with Docker would be a great fit. Looking forward to hearing from you! — Alex"},
                    {"day": 3, "subject": "Checking in on the process", "body": "Hi there! I wanted to follow up on my interview for the Senior Python Developer role. I'm still very interested in joining Tech Innovations Inc. and contributing my FastAPI and PostgreSQL expertise. Please let me know if there's any additional information I can provide. Thanks again! — Alex"},
                    {"day": 14, "subject": "Final follow-up", "body": "Best of luck with your hiring process! I've truly enjoyed learning about Tech Innovations Inc. over the past couple of weeks. Regardless of the outcome, I've gained valuable insights. I'd love to stay in touch for future opportunities. — Alex"},
                ],
            },
            "status": "completed",
            "progress": 100,
        }

    # ---- /v1/pipeline/download ----
    def download_document(self, job_id, document_type, format_type, tone=None) -> bytes:
        """Return a small fake PDF bytes."""
        # Build a minimal valid PDF
        content = f"%PDF-1.4\n%Mock {document_type} for HireAI\n%%EOF\n".encode()
        return content

    # ---- /v1/pipeline/{job_id}/documents ----
    def list_documents(self, job_id: str) -> dict:
        return {
            "documents": [
                {"type": "cover_letter", "tone": "formal", "title": "Cover Letter - Formal", "formats": ["pdf", "docx", "txt"]},
                {"type": "cover_letter", "tone": "confident", "title": "Cover Letter - Confident", "formats": ["pdf", "docx", "txt"]},
                {"type": "cover_letter", "tone": "conversational", "title": "Cover Letter - Conversational", "formats": ["pdf", "docx", "txt"]},
                {"type": "cold_email", "title": "Cold Outreach Email", "formats": ["pdf", "docx", "txt"]},
                {"type": "linkedin_dm", "title": "LinkedIn DM Template", "formats": ["pdf", "docx", "txt"]},
                {"type": "resume", "title": "Optimized Resume", "formats": ["pdf", "docx", "txt"]},
            ]
        }

    # ---- /v1/interview/start ----
    def start_interview(self, user_id, job_description) -> dict:
        session_id = f"int_{user_id}_{int(time.time())}"
        first_q = "Tell me about yourself and why you're interested in this role."
        return {"session_id": session_id, "question": first_q}

    # ---- /v1/interview/chat ----
    def chat_interview(self, session_id, answer) -> dict:
        """Progress through 3 mock answers then finish."""
        # Simple progression based on answer content
        answers = [
            "I'm a Python developer with 3 years experience.",
            "I've used FastAPI for building APIs.",
            "I have experience with Docker and PostgreSQL.",
        ]
        questions = [
            "Tell me about your experience with Python.",
            "What's your experience with FastAPI?",
            "Describe your Docker and PostgreSQL experience.",
        ]
        scores = [8, 9, 7]

        # Check if this answer matches one of our script answers
        answer_lower = answer.lower().strip()
        matched_idx = None
        for i, a in enumerate(answers):
            if a.lower().strip() == answer_lower:
                matched_idx = i
                break

        if matched_idx is not None:
            score = scores[matched_idx]
            suggestion = f"Consider mentioning {questions[matched_idx] if matched_idx < len(questions) else 'specific experience'}."
            next_idx = min(matched_idx + 1, len(questions) - 1)
            next_question = questions[next_idx] if next_idx < len(questions) else "Thank you for your answers. That concludes the mock interview."
        else:
            # Unrecognized answer - give a generic response
            score = 5
            suggestion = "Try to be more specific about your experience."
            next_question = "Can you tell me more about your experience with Python?"

        return {
            "score": score,
            "critique": f"Good start! {suggestion}",
            "suggestion": suggestion,
            "next_question": next_question,
        }

    # ---- /health ----
    def health_check(self) -> dict:
        return {"status": "healthy"}


# ===========================================================================
# Module-level client picker
# ===========================================================================
def _pick_client(user_profile_id: str = ""):
    if AI_MOCK:
        return AIClientMock(user_profile_id)
    return AIClientReal()


# Convenience functions used by the views
_ai_client = _pick_client()


def run_pipeline(
    user_profile_id: str,
    job_input_type: str,
    job_input_content: str,
    job_description_file: Optional[Any] = None,
    resume_file: Optional[Any] = None,
) -> dict:
    """Call the appropriate client (real or mock)."""
    return _ai_client.run_pipeline(user_profile_id, job_input_type, job_input_content,
                                   job_description_file, resume_file)


def get_status(job_id: str) -> dict:
    return _ai_client.get_status(job_id)


def download_document(job_id, document_type, format_type, tone=None) -> bytes:
    return _ai_client.download_document(job_id, document_type, format_type, tone)


def list_documents(job_id: str) -> dict:
    return _ai_client.list_documents(job_id)


def start_interview(user_id: str, job_description: str) -> dict:
    return _ai_client.start_interview(user_id, job_description)


def chat_interview(session_id: str, answer: str) -> dict:
    return _ai_client.chat_interview(session_id, answer)


def health_check() -> dict:
    return _ai_client.health_check()