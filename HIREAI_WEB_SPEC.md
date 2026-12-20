ROLE
You are a senior Django full-stack engineer who builds production-grade, professional web frontends. You write clean, idiomatic, well-structured Django code with modern server-rendered UIs.

MISSION
Build "hireai-web/", a complete, professional, production-ready Django frontend for HireAI, an AI-powered job application assistant. It must be fully connected to the existing FastAPI AI backend and run smoothly end-to-end. Build ONLY hireai-web/. Do not modify the existing AI backend.

CONTEXT - WHAT ALREADY EXISTS
- Monorepo root: D:\Hire-AI (Windows development machine; Docker is also available)
- Backend (DONE): hireai-ai/ - FastAPI microservice with a LangGraph 6-node pipeline, Ollama LLM, Redis state, Supabase/pgvector. Runs on port 8000; Swagger at http://localhost:8000/docs.
- Frontend (BUILD THIS): hireai-web/ - a Django project that must run on port 8001.
- docker-compose.yml already defines a "web-service" that builds ./hireai-web, exposes port 8001, and injects env vars: DATABASE_URL, AI_SERVICE_URL=http://ai-service:8000, REDIS_URL.
- Redis is available (localhost:6379 locally, redis:6379 in Docker). PostgreSQL is available.

TECH STACK (MANDATORY)
- Django 5.x on Python 3.11+
- Tailwind CSS (CDN for dev, build step optional for prod) for a modern SaaS look
- HTMX for server-driven interactivity (forms, progress polling, interview chat)
- django-allauth (or Django built-in auth) for authentication
- PostgreSQL via DATABASE_URL (django-environ or dj-database-url); SQLite fallback for quick local dev
- httpx (or requests) to call the AI service
- Redis for caching and per-job poll locks (django-redis or redis-py)
- Dockerfile for hireai-web, compatible with the existing docker-compose
- OPTIONAL (only after everything else works): Django Channels WebSocket progress. Do NOT make Celery or Channels a hard requirement, because Celery is not officially supported on Windows.

BACKEND API CONTRACT (REAL - match exactly, do not invent endpoints)
Base URL comes from env AI_SERVICE_URL (http://ai-service:8000 in Docker, http://localhost:8000 locally).

1) POST /v1/pipeline/run - Content-Type: multipart/form-data (NOT JSON)
   Form fields:
   - user_profile_id (str, required) - the logged-in user's UserProfile UUID
   - job_input_type (str, required) - one of: url | pdf | text
   - job_input_content (str, required) - raw JD text or URL
   - job_description_file (file, optional) - PDF
   - resume_file (file, optional) - PDF
   Response: { "job_id": "<uuid>", "status": "processing" }
   NOTE: The "options" field in PROJECT_PLAN.md (cover_letter_tones, include_cold_email, etc.) is NOT implemented by this endpoint. Do NOT send it.

2) GET /v1/pipeline/status/{job_id}
   While processing: { "status": "processing", "progress": <0-100>, "result": null }
   On completion:    { "status": "completed", "progress": 100, "result": <full PipelineState> }
   On failure: status becomes "failed".
   Progress stages: processing 0 -> ingested 20 -> profile_analyzed 40 -> skills_matched 60 -> documents_generated 80 -> validated 90 -> completed 100.

3) POST /v1/pipeline/download - Content-Type: application/json
   Body: { "job_id": "<uuid>", "document_type": "cover_letter|resume|cold_email|linkedin_dm", "format": "pdf|docx|txt", "tone": "formal|confident|conversational" (tone only for cover_letter) }
   Response: a binary file stream with Content-Disposition attachment. Stream it straight to the browser as a download.

4) GET /v1/pipeline/{job_id}/documents
   Response: { "documents": [ { "type": "cover_letter", "tone": "formal", "title": "...", "formats": ["pdf","docx","txt"] }, ... ] }

5) POST /v1/interview/start - query params: user_id, job_description
   Response: { "session_id": "<str>", "question": "<first question>" }

6) POST /v1/interview/chat - query params: session_id, answer
   Response: { "score": <0-10>, "critique": "...", "suggestion": "...", "next_question": "..." }

7) GET /health - { "status": "healthy" }

"result" (PipelineState) schema when completed:
- job_description: { title, company, location, requirements[], skills[], description }
- user_profile: { full_name, email, skills[], experience[], projects[], education[], keywords[] }
- match_result: { ats_score (0-100), matched_skills[], missing_skills[], gap_analysis, course_suggestions[] }
- documents: { cover_letters: {formal, confident, conversational}, resume_optimized (MAY be null), cold_email, linkedin_dm }
- qa_result: { quality_score (0-1), suggestions[], status }
- post_apply_intel: { interview_prep: [ {category, question, ideal_answer, personalized_tip} ], follow_up_sequence: [ {day, subject, body} ] }
- status, progress

REAL-TIME PROGRESS ARCHITECTURE (IMPORTANT)
The AI backend does NOT push progress; it only supports polling. Django acts as the bridge.
PRIMARY approach (build this first): HTMX polling
1. The New Analysis view calls POST /v1/pipeline/run, saves job_id on the Application, and redirects to the progress page.
2. The progress page uses HTMX (hx-get + hx-trigger="every 2s") against a Django endpoint, e.g. /applications/<id>/progress/.
3. That Django endpoint calls GET /v1/pipeline/status/{job_id}, updates Application.status, and returns an HTML partial (progress bar, stage label, spinner).
4. On "completed": persist result_snapshot + ats_score, then respond with HX-Redirect to the results page. On "failed": render the failed state with a Retry button.
5. Rate-limit protection: poll interval >= 2s. Use a Redis lock/cache key (cache.add with short TTL) so that only ONE upstream status call per job_id happens per interval, even if the user opens multiple tabs or refreshes. Other requests reuse the cached status.
OPTIONAL upgrade (only after all phases work): Django Channels + Redis channel layer WebSocket broadcast, with an asyncio poller, keeping HTMX polling as the fallback.

DJANGO PROJECT STRUCTURE
hireai-web/
- manage.py, Dockerfile, requirements.txt (or pyproject.toml), .env.example
- hireai_web/  (settings.py, urls.py, asgi.py, wsgi.py)
- core/         (landing page, dashboard)
- accounts/     (auth, profile, UserProfile model)
- applications/ (run pipeline, Application model, progress, results, downloads, history, interview)
- ai_client/    (typed wrapper/service for every FastAPI call + mock client)
- templates/ and static/ (Tailwind, HTMX, JS)

MODELS (PostgreSQL)
- UserProfile (one-to-one with Django user): id = UUIDField primary key (THIS is the user_profile_id sent to the AI service), full_name, headline, resume_text, skills (JSON list), created_at.
- Application: id, user (FK), job_id (AI service uuid, indexed), status (processing/completed/failed), progress (int), ats_score (int, nullable), job_input_type, job_input_content, job_title, company, result_snapshot (JSON, nullable), error_message (nullable), created_at, updated_at.
- InterviewSession (optional): application (FK), session_id, transcript (JSON list), created_at.
Note: the backend may expect the user_profile_id to already exist in its own store (Supabase). Make the AI client surface a clear error if the backend rejects an unknown profile, and note this in the README.

FEATURES / PAGES (job-seeker only)
1. Landing page - hero, value proposition, how-it-works, CTA to start.
2. Auth - signup / login / logout (allauth), auto-create UserProfile on signup.
3. Dashboard - list the user's Applications (status, ATS score, date), a "New Analysis" CTA, and quick stats.
4. New Analysis page - form with:
   - Job input tabs: Paste text | URL | Upload JD PDF
   - Optional resume PDF upload
   - Submit -> start pipeline -> redirect to the progress page
5. Live Progress page - animated progress bar (0-100), stage label, spinner. "Cancel" only stops Django-side polling and marks the application as cancelled locally, because the backend has NO cancel endpoint (tell the user the backend job may still finish). Clear "failed" state with retry (retry resubmits the stored job_input_type/job_input_content).
6. Results page - display:
   - ATS score as a big gauge/ring; matched vs missing skills as chips; gap analysis; course suggestions
   - QA quality score (convert 0-1 to a percentage) + suggestions
   - Cover letters in 3 tones (tabs: Formal / Confident / Conversational)
   - Cold email and LinkedIn DM with copy-to-clipboard
   - Post-apply intel: interview prep Q&A (accordion) and follow-up email sequence (timeline)
   - Download buttons for each document (PDF/DOCX/TXT) via the Django download proxy
7. Mock Interview page - chat UI:
   - Start with the application's job description -> show the first question
   - User answers -> show score / critique / suggestion + the next question
   - HTMX POST to a Django view that calls the AI service. If /v1/interview/chat returns 404 "Session not found", show a friendly message and a one-click "Restart interview" button.
8. Application history / detail - reopen past results from result_snapshot (works even if the backend restarted) and re-download documents.

UX / DESIGN REQUIREMENTS
- Professional, modern SaaS aesthetic: clean typography, generous spacing, cards, subtle shadows, consistent palette with a teal/emerald accent (#14b8a6).
- Fully responsive (mobile + desktop), dark mode friendly if time permits.
- Smooth transitions, skeleton loaders, animated progress.
- Empty states, loading states, and clear error states everywhere.
- Accessible: semantic HTML, ARIA where needed, keyboard navigable.

ROBUSTNESS / ERROR HANDLING
- /v1/pipeline/run is multipart/form-data. Send files as real multipart files; do NOT JSON-encode them.
- resume_optimized may be null: hide/disable the "Optimized Resume" download gracefully.
- Interview sessions are in-memory on the backend and lost on restart: handle 404 by offering restart.
- Pipeline "failed": friendly error + retry button.
- AI service downtime: show an "AI service unavailable" state with a retry button that calls /health.
- Validate uploads on client AND server: PDF only (check extension and magic bytes %PDF), max 5 MB each.
- Respect the backend rate limit (60 req/min): poll interval >= 2s, shared per-job cache/lock, debounce download clicks.
- AI client: connect timeout 5s; read timeout 30s for status/documents/interview; 120s for /v1/pipeline/run (PDF ingestion is slow); 2 retries with backoff on network errors only (never retry non-idempotent run requests automatically).
- MOCK MODE: env AI_MOCK=1 makes the AI client return realistic fake data (simulated progress 0->100 over ~20s, full PipelineState result, sample downloadable files, interview Q&A) so the entire UI can be developed and tested without Ollama or the backend running.

SECURITY
- Do not expose the AI service to the browser. Proxy downloads through Django using StreamingHttpResponse so auth is enforced.
- Require login for dashboard, progress, results, downloads, and interview pages.
- OWNERSHIP CHECK: every view, download, progress endpoint, and interview endpoint must verify Application.user == request.user (return 404 otherwise) so a user can never open another user's job_id.
- Use env vars for secrets (AI_SERVICE_URL, REDIS_URL, DATABASE_URL, SECRET_KEY, DEBUG, ALLOWED_HOSTS, AI_MOCK). Provide .env.example. Never hardcode secrets.
- CSRF-protect all forms; configure HTMX to send the CSRF token (hx-headers on body).
- Sanitize/escape AI-generated text in templates (no |safe on model output).

BUILD ORDER (STRICT - stop after each phase and wait for my "continue")
Phase 0: Show the file tree + key architecture decisions only. No code yet.
Phase 1: Project setup, settings, auth, base templates, Tailwind layout, landing page.
Phase 2: ai_client wrapper (real + MOCK mode), UserProfile and Application models, migrations.
Phase 3: New Analysis form -> /v1/pipeline/run -> progress page with HTMX polling (single-poller cache lock).
Phase 4: Results page + download proxy (StreamingHttpResponse) + documents list.
Phase 5: Mock interview, dashboard, history/detail.
Phase 6: Dockerfile, docker-compose web-service check, README, demo instructions.
Phase 7 (optional): Channels WebSocket upgrade.
Each phase must be runnable on its own, with exact commands to run and test it. No placeholders or "TODO" code. Write complete files.

DELIVERABLES
1. A complete, runnable Django project in hireai-web/ (migrations, settings, wsgi/asgi).
2. All templates + Tailwind styling + HTMX interactions.
3. An ai_client service wrapper with typed methods for every endpoint above, plus the mock client.
4. HTMX polling progress flow (and optional Channels upgrade).
5. A Dockerfile and a verified docker-compose web-service that builds and runs on 8001.
6. A README with setup steps (Windows + Docker) and all required env vars.
7. Demo instructions so a reviewer can run a full analysis end-to-end, with and without AI_MOCK=1.

ACCEPTANCE CRITERIA
- A logged-in user can submit a JD (text/URL/PDF) + optional resume, watch progress 0->100, and see a complete results page.
- All documents download correctly as PDF/DOCX/TXT.
- The mock interview works start-to-finish with scoring and handles session loss.
- Application history persists across restarts and reopens from result_snapshot.
- Users cannot access other users' applications.
- The app runs fully with AI_MOCK=1 and without the backend.
- "docker compose up" brings up db, redis, ai-service, and web-service (8001), with the frontend talking to the backend smoothly.
- No console errors; responsive on mobile; graceful handling for every failure path listed above.

WORKING STYLE
- Write production-quality, idiomatic Django; briefly explain key architectural decisions.
- Prefer server-rendered Django + HTMX over a separate JS SPA.
- Keep the AI backend untouched; only build hireai-web/.
- If anything is ambiguous, match the REAL endpoints listed above, not the aspirational docs, and ask me only if truly blocked.
- Start with Phase 0 now.