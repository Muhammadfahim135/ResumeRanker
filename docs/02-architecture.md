# Architecture

```mermaid
flowchart LR
  B[Browser<br>React app] -->|/api| A[FastAPI]
  A --> S[Services]
  S --> N[NLP engine<br>parsing, matching]
  S --> W[Writing aids<br>suggestions, questions, assistant]
  S --> D[(PostgreSQL<br>+ pgvector)]
  S --> F[(Encrypted files)]
  S --> P[Background workers<br>read and score resumes]
  P --> N
  W -.optional.-> L[LLM provider]
```

One API process serves requests and reads resumes in background threads. The web app is a set of static
files. Nothing else is needed: no queue, cache or paid service.

## Code

| Folder | Contents |
|---|---|
| `backend/app/core` | Settings, database session, security, errors, rate limits |
| `backend/app/models` | Tables |
| `backend/app/schemas` | Input and output of the API, with validation |
| `backend/app/api` | Endpoints and access checks |
| `backend/app/services` | What the application does: accounts, uploads, screening, analytics, storage, mail |
| `backend/app/nlp` | Text to structured resume, and scores. Knows nothing of the database |
| `backend/app/ai` | Analysis, improvement, interview questions, job drafts, assistant, LLM connection |
| `backend/app/reports` | One report structure, written as PDF, Excel or CSV |
| `backend/evaluation` | Labelled data, and scripts that measure ranking, parsing and speed. Not part of the app |
| `backend/alembic` | Database migrations |
| `frontend/src/pages` | One file per page, by role |
| `frontend/src/components` | Shared parts. `components/ui` is shadcn/ui |
| `frontend/src/lib` | API client, types, formatting |

## From upload to score

1. The upload is checked: size, real file type (not the name), readable, not password-protected, not a duplicate.
2. The file is encrypted and stored under a random name. The resume is marked as waiting.
3. A worker has the text extracted in a separate process, using OCR for scans. If that process crashes or takes too long, only this file fails. The worker then finds sections, contact details, roles, education and skills. Each detail gets a confidence and a reason.
4. Passages are turned into vectors and stored in pgvector.
5. If the resume was uploaded for a job, it is scored. Every signal is stored with its evidence.
6. A correction by hand is stored as a new version, and the affected scores are calculated again.

When a job, its weights or the engine change, older scores are marked "out of date" until the screening
runs again. Scores never change silently.

## Data

| Table | Holds |
|---|---|
| `users`, `roles`, `recruiters` | Accounts |
| `refresh_sessions`, `auth_tokens` | Signed-in devices, and one-time links. Only hashes are stored |
| `jobs`, `job_requirements`, `job_skills` | Jobs |
| `candidates`, `applications` | People, and their stage for each job |
| `resumes`, `resume_versions`, `resume_chunks`, `extracted_skills` | Files, what was read, passages with vectors |
| `screening_runs`, `screening_results`, `screening_history` | Scores with evidence, and what happened when |
| `resume_analyses`, `interview_questions`, `candidate_comparisons`, `comparison_members` | Results people saved |
| `assistant_conversations`, `assistant_messages` | Assistant |
| `skills`, `notifications`, `activity_logs`, `platform_settings` | Skill list, messages, audit log, settings |

A stage belongs to an application, not to a person: someone can be shortlisted for one job and on hold for
another.

## Access

| | Recruiter | Candidate | Administrator |
|---|---|---|---|
| Own jobs, candidates, scores, reports | Yes | | |
| Own resume, analysis, improvement | | Yes | |
| Accounts, settings, audit log | | | Yes |
| Platform totals | | | Yes |
| Another person's records | No | No | No |

Every query is limited to the signed-in owner. Asking for someone else's record gives "not found", so that
even its existence stays private. Candidates see only what they uploaded themselves, not recruiters' scores.

## Security

- **Passwords**: hashed with Argon2. Failed sign-ins look the same whether or not the account exists.
- **Sessions**: a 15-minute access token kept in memory, and a 7-day refresh token in an HTTP-only, same-site cookie. The refresh token changes at each use, and using an old one ends the session.
- **Links by mail**: work once, and expire after 30 minutes (reset) or 48 hours (confirmation).
- **Uploads**: PDF, Word and plain text only, checked by content, with limits on size, pages, page dimensions and unpacked size. A body is accepted only from someone signed in. Files are encrypted when `FILE_ENCRYPTION_KEY` is set, which production requires, and are never served directly.
- **Request size**: 1 MB, except uploads.
- **Rate limits** on sign-in, registration, mail, uploads and heavy work. Twenty failed sign-ins for one account in 15 minutes block it for a while, from any address.
- **Reports**: cells that a spreadsheet could run as a formula are made harmless.
- **Audit log**: sign-ins, changes, exports and deletions. Administrators see it without candidate names.
- **Server logs** hold no resume text, search words or database values: errors are logged by type and place, and addresses without their query.
- **Secrets** come from the environment. The app does not start without them.

These measures are covered by automated tests (`test_security.py`, `test_access.py`, `test_auth.py`). Nobody
has carried out an independent security review.

## Privacy and fairness

- Names, contact details and protected characteristics are removed before scoring, and before text reaches an LLM. The assistant replaces candidate names with "Candidate 1".
- The assistant declines questions about protected characteristics, and requests to decide who to hire.
- Only people change a stage. No score rejects or moves anyone.
- Deleting a candidate removes the profile, files, scores, notes and vectors, and the saved comparisons and assistant conversations about that person. The name is taken out of the activity log. Deleting an account removes everything it owns.
- Everyone can download their data as JSON.
- Reports leave out email, phone and location. Someone has to choose to include them, and the choice is in the activity log.

Rules alone cannot guarantee fairness; see the [limits](04-matching-engine.md#limits).

## The LLM connection

`app/ai/provider.py` has one interface with two implementations: Anthropic, and any server with an
OpenAI-style API. It is used for resume suggestions, interview questions, job descriptions and the wording of the
assistant's answers. Scores and the resume analysis never use it.

Text about a candidate is compared with its source, and rejected when it contains a number, skill, degree or
name that the source does not. For interview questions this applies to the fact each question is based on. Job
descriptions have no such source, so added lines are marked for the recruiter instead. When a call fails or
nothing usable comes back, the built-in result is shown with a note.
