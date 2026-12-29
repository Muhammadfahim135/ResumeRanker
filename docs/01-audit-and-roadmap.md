# Technical assessment and upgrade plan

Assessment date: 29 December 2026. It describes the project as it was **before** the 2.2 upgrade, so that
each change can be traced to a reason. All 16 findings below were addressed in 2.2, and the
[changelog](../CHANGELOG.md) says how. What is still open is in [section 6](#6-still-open).

## 1. What exists

ResumeRanker is a working full-stack application, not a prototype. It was kept, and improved in place.

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL with pgvector |
| Text processing | PyMuPDF with Tesseract OCR, python-docx, spaCy, NLTK, scikit-learn TF-IDF, `all-MiniLM-L6-v2` sentence embeddings |
| Web app | React 19, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Query, Recharts |
| Security | Argon2 passwords, short access tokens with rotating refresh cookies, per-owner access checks, optional file encryption |
| Delivery | Docker Compose with nginx, and a start without Docker (`dev.py`) |

Worth preserving, and preserved:

- The score does not depend on other candidates, because TF-IDF weights come from a fixed corpus and the job.
- Parts of the score that cannot be assessed are left out visibly, not counted as zero.
- Personal details are removed before scoring. Nobody is rejected automatically.
- Every record is checked against its owner, and other people's records answer "not found".

## 2. State before the upgrade

| Check | Result |
|---|---|
| Frontend tests | 25 of 25 passed |
| Frontend type check, lint and build | Passed, with 3 lint warnings |
| Backend tests | 209 of 209 passed, in 4 min 50 s with two workers |
| Known vulnerabilities, npm packages | None |
| Known vulnerabilities, Python packages | 1 moderate, in Pillow (`GHSA-rr9w-vmjp-9cg9`). No fixed release exists yet |
| Secrets in files Git would track | None found |

## 3. Findings

**Confirmed** means the problem was reproduced with a small input. **By reading** means it follows from the
code and was not triggered.

| # | Finding | Evidence | Severity |
|---|---|---|---|
| 1 | A tiny PDF with a huge page size makes OCR request several gigabytes of memory | Confirmed by arithmetic: a 788-byte file asks for a 44,000 × 44,000 pixel image | High |
| 2 | A link longer than 300 characters is stored, and then the stored resume cannot be read back | Confirmed | High |
| 3 | A paragraph over 4,000 characters makes the whole resume fail | Confirmed | Medium |
| 4 | Text clean-up slows down with the square of the length of a run of spaces | Confirmed: 6.9 s for 16,000 spaces | Medium |
| 5 | Column detection slows down with the square of the number of lines | Confirmed: 0.6 s for 4,000 lines | Low |
| 6 | A corrected phone number of 61 to 160 characters does not fit its database column, so saving fails | By reading | Low |
| 7 | A bullet that mentions a period ("from 2021 to 2022") becomes a job of its own | Confirmed | Medium |
| 8 | Decorated or combined headings ("=== SKILLS ===", "Education / Certifications") are missed | Confirmed | Medium |
| 9 | Names written before an email with a dash, single-word names and "UC Berkeley" are missed | Confirmed | Medium |
| 10 | "20 years in business" in a pasted advert becomes the experience requirement, and its degree is ignored | By reading | Medium |
| 11 | Search by meaning filters by owner after an approximate index lookup, so results can go missing | By reading | Medium |
| 12 | Files are parsed inside the API process, so a crash in the PDF library stops the API | By reading | High |
| 13 | Exports always contain email addresses and phone numbers | By reading | Medium |
| 14 | Error logs can contain resume text, and access logs contain names typed in search boxes | By reading | Medium |
| 15 | No limit on the size of a request outside nginx, and no sign-in limit per account | By reading | Medium |
| 16 | Production accepts "localhost" anywhere in the public address, and serves the API documentation | By reading | Low |

Missing compared with the goals of this upgrade: plain text resumes, filling a job from a pasted advert, retry
and progress for uploads, a dark theme, matched skills in the ranking table, an evaluation of TF-IDF against
semantic matching, automated checks on GitHub, screenshots and a license.

## 4. Plan

1. Parser and extraction: fix findings 1 to 9 with a test for each, add TXT, isolate extraction in a child process.
2. Measure keyword, semantic, skill and combined ranking on labelled data before changing any weight.
3. API, security and privacy: findings 10 to 16.
4. Web app: ranking table, pasted adverts, uploads with progress and retry, dark theme, accessibility.
5. Tests, benchmarks, a check of the running app, then documentation.

Rules followed throughout: no destructive database change, no new heavy dependency, no invented figure, and
nothing is pushed or deployed without the owner's approval.

## 5. Decisions that shape the project

| Decision | Reason |
|---|---|
| Pipeline status belongs to an **application** (candidate + job), not to the candidate | One person can be shortlisted for one job and on hold for another |
| TF-IDF weights come from a **fixed reference corpus** plus the job | A score depends only on the job and the resume. Uploading another resume never changes someone else's score, so rankings are reproducible |
| Signals that cannot be assessed are **excluded and their weight redistributed**, visibly | Missing data is not silently scored as zero or as full marks |
| Personal details are **removed before scoring** | Names, contact details, birth dates, gender and similar lines cannot influence a score |
| Exceeding the maximum experience is **never penalised** | It is a common proxy for age |
| Every AI feature has a **built-in engine**; an LLM is optional | The product works without paid APIs, and each output is labelled with what produced it |
| Admins see **aggregates, not candidates** | Running the platform does not require access to applicants' personal data |

## 6. Still open

| Item | Why it is open |
|---|---|
| Pillow `GHSA-rr9w-vmjp-9cg9` | No fixed release exists. It concerns `ImageMath`, which this project does not use |
| Docker images have never been built | The development computer has no Docker. The workflow on GitHub builds them |
| Reading files has a time limit but no memory limit | It cannot be tested on the development computer. In Docker, set `mem_limit` for the API |
| Rate limits are kept in memory | Correct for one API process only. See [Deployment](05-deployment.md#growing) |
| Accuracy on real resumes is unknown | All test data is invented, because real resumes are personal data |
| No license file | A choice for the owner. PyMuPDF is under the AGPL or a commercial license, which AGPL-3.0 for this project would fit |
| English only | The skill list, headings and embedding model assume it |
