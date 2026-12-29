# ResumeRanker

Resume screening that shows its reasons. ResumeRanker reads PDF, Word and text resumes, compares them with
a job description, and explains every score with the passages and skills behind it. Recruiters stay in
charge: the software never moves, rejects or selects anyone.

![The ranking page: candidates with their score, skills found and missing, and background](docs/images/ranking.png)

- **Recruiters** post jobs or paste an advert, upload resumes, review rankings, compare people, prepare interviews and export reports.
- **Candidates** upload their own resume and get an analysis and clearer wording for it.
- **Administrators** manage accounts and settings, and see totals only, never candidate details.

Everything works without a paid AI service. An LLM can be connected to help with writing. It never changes a score.

**Built with** Python, FastAPI, SQLAlchemy, PostgreSQL with pgvector, scikit-learn, spaCy, NLTK,
sentence-transformers, PyMuPDF with Tesseract OCR, React, TypeScript, Vite, Tailwind CSS and shadcn/ui.

| Dashboard | Candidate |
|---|---|
| ![Dashboard with totals, applications per day and score distribution](docs/images/dashboard.png) | ![Candidate page with strengths, gaps and the parts of the score](docs/images/candidate.png) |
| **Dark theme** | **Upload** |
| ![The ranking page in the dark theme](docs/images/ranking-dark.png) | ![Upload results, one line per file](docs/images/upload.png) |

All people, resumes and companies in the pictures and sample data are invented.

## Start it

### Without Docker

Needs Python 3.12 or 3.13, and Node 24.15 or later.

```
python dev.py --demo
```

The first run installs the packages, creates `.env` with new secrets, downloads the language models,
sets up a private PostgreSQL on port 5433 and loads sample data. Allow about 20 minutes, and
3 GB of disk space. After that, `python dev.py` starts everything.

Open <http://localhost:5173>. Ctrl+C stops the app; `python backend/manage.py db stop` stops the
database.

### With Docker

These images have not been built on the development computer, which has no Docker. The workflow in
`.github/workflows/ci.yml` builds them on GitHub.

```
python backend/manage.py env
docker compose up --build
docker compose exec api python manage.py demo
```

Open <http://localhost:8080>. The first line creates `.env`; without Python on the computer, run it as
`docker run --rm -v "${PWD}:/app" python:3.12-slim python /app/backend/manage.py env`. The last line
is optional and loads the sample data.

### Sign in

The sample data has three accounts. Their password is `DEMO_PASSWORD` in your `.env`, generated on
your computer.

| Account | Role |
|---|---|
| `recruiter@example.com` | Recruiter, with jobs, candidates and scores |
| `candidate@example.com` | Candidate, with a resume |
| `admin@example.com` | Administrator |

Without sample data, register as a recruiter on the sign-up page. For an administrator, set
`FIRST_ADMIN_EMAIL` and `FIRST_ADMIN_PASSWORD` in `.env`, then run `manage.py admin` (Docker does this
at start).

**Two things to know**

- After a start, the language models take about half a minute to load. The first upload or scoring waits for them.
- Without a mail server, messages such as password resets are saved as files in `backend/var/outbox`.

## What it does

| Area | What you get |
|---|---|
| Resume parsing | PDF, Word, text and scanned files, several at once, with progress and retry. Finds duplicates, shows how sure it is of each detail, and keeps your corrections as versions |
| Matching | Five signals with weights you set: keywords, meaning, skills, experience, education |
| Ranking | Scores with evidence, sorting, filters by skill, years and education, results that need a check by hand, and people already on file who fit |
| Jobs | Job editor, reading a pasted advert, draft writer, and a check for wording that puts applicants off |
| Skill gap | Skills found, missing and related, by category |
| Interviews | Technical, HR, behavioural, scenario and project questions, with what to listen for |
| Improvement | Clearer wording that keeps to the facts in the resume, saved as a separate Word draft |
| Other jobs | Best jobs and departments for one person |
| Comparison | Two to five people next to each other |
| Search by meaning | Finds people by what they describe, not only by the same words |
| Assistant | Questions about your own records, answered from the database |
| Pipeline | Eight stages, changed only by people, with notes and history |
| Dashboard, analytics | Counted from the database, with date and job filters |
| Reports | PDF, Excel and CSV. Contact details are left out unless you include them |

## How it works

```mermaid
flowchart LR
  U[Resume<br>PDF, Word, text] --> X[Extract text<br>OCR for scans]
  X --> P[Find roles, skills,<br>education]
  P --> R[Remove<br>personal details]
  J[Job] --> S
  R --> S[Five signals]
  S --> E[Score with<br>evidence]
  E --> H[A person decides]
```

A FastAPI service reads and scores resumes, PostgreSQL stores them with their vectors, and a React app shows the
results. [Architecture](docs/02-architecture.md) describes the parts, the data model and access rules.

### How a score is made

`overall = Σ weight × signal`, with every signal from 0 to 100.

| Signal | Default weight | Method |
|---|---|---|
| Keywords | 15% | TF-IDF and cosine similarity |
| Meaning | 25% | Sentence embeddings of each requirement and each passage |
| Skills | 35% | Required (80%) and preferred (20%) skills. One that is only listed earns less than one shown in the work |
| Experience | 15% | Years in related roles, and how related they are |
| Education | 10% | Level and field |

A signal that cannot be judged is left out and its weight is shared among the others. A score depends
only on the resume, the job and the weights, so the same input always gives the same score, whoever
else applied. [The matching engine](docs/04-matching-engine.md) has the formulas.

**What a score is not.** It says how closely a document matches a job description. It does not measure a
person's ability, and a low score is not a reason to reject someone. Names, contact details, birth dates,
gender, religion, nationality and similar details are removed from the text before scoring.

### TF-IDF or embeddings?

**TF-IDF** counts words and gives rare ones more weight. It is fast, and easy to explain because the matching
words can be shown. But "led a team" and "managed engineers" share nothing. **Embeddings** turn a sentence into a
vector, so different words with a similar meaning come out close. They miss some exact terms and are harder to
explain.

This project measures both instead of assuming. Ten jobs and 60 invented resumes, with a hand-written grade for each:

| Method | nDCG@6 (95% interval) | Pairs in the right order |
|---|---|---|
| Keywords (TF-IDF) | 0.926 (0.91 to 0.94) | 81% |
| Meaning (embeddings) | 0.949 (0.94 to 0.96) | 91% |
| All five signals, default weights | 0.943 (0.93 to 0.96) | 89% |

On this set, meaning ranks people better than keywords. The combined score is not better than meaning alone; it is used
because each part can be explained and weighted. Keywords add nothing measurable here, and keep a small weight
because they show exact terms. **This is a small invented set with one author, so it compares methods and does not
predict accuracy on real applicants.** [Method and full results](docs/04-matching-engine.md#measured-ranking-quality).

## Connect an LLM (optional)

Set these in `.env` and restart the API:

```
AI_PROVIDER=anthropic
AI_MODEL=claude-opus-5-6
```

```
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

In Docker, put a key in `AI_API_KEY`. Claude Opus 5.6 needs 30-day data retention on the account; with
zero data retention, use another model. For a local or other server, set
`AI_PROVIDER=openai_compatible` with `AI_BASE_URL` and `AI_MODEL`.

The LLM then writes job descriptions, interview questions, resume suggestions and the wording of the
assistant's answers. Scores and the resume analysis never use it.

- Names and contact details are removed from what it receives. The assistant sends "Candidate 1" instead.
- Text about a candidate that contains a fact missing from the resume is thrown away. In a job
  description, lines you did not write are marked, so read them before you save.
- Every result says what wrote it. If a call fails, the built-in engine answers instead.

The rest of the resume text is sent. Check that your privacy rules allow that.

## Develop

```
backend/      FastAPI, SQLAlchemy, NLP engine    app/ai  app/nlp  app/services  app/api
backend/evaluation/   labelled data and measurements
frontend/     React, TypeScript, Tailwind, shadcn/ui
sample_data/  13 invented resumes, 4 jobs, and files that must be refused
docker/       images and nginx configuration
```

Settings are environment variables or lines in `.env`; [.env.example](.env.example) lists them all. Never commit `.env`.

Run in `backend/`, with its `.venv` active:

```
python -m pytest -n 3 --dist loadfile
ruff check .
python scripts/check_migrations.py
python -m evaluation.ranking        # keywords against meaning
python -m evaluation.parsing        # how much of a resume is read correctly
python -m evaluation.benchmark      # speed
```

Run in `frontend/`:

```
npm test
npm run lint
npm run build
```

The backend tests use the separate `resumeranker_test` databases, never your data. Each test process needs about 1 GB
of memory.

## Limits

- English only. The skill list has about 370 entries and leans towards software, data, marketing and office work.
- Accuracy on real resumes has not been measured, because all test data is invented. Unusual layouts can be read in the wrong order; corrections by hand fix this.
- Removing personal details follows rules, so an unusual wording can remain. Check results across groups, as your local law requires.
- One API process does everything, which suits a team with thousands of resumes, not a public service. See [Growing](docs/05-deployment.md#growing).
- Not tested: the Docker images, a real LLM, a real mail server, and many users at once. See [what was checked](docs/05-deployment.md#what-was-checked).

## Ideas for later

- An evaluation on real, consented and anonymised resumes, graded by several recruiters.
- More languages, with a multilingual embedding model.
- Fairness checks that compare results between groups.
- A separate worker for reading resumes, and shared rate limits, for several API processes.

## Documentation

- [Assessment and upgrade plan](docs/01-audit-and-roadmap.md): what was found, and what is still open
- [Architecture](docs/02-architecture.md): structure, data model, security, privacy
- [API](docs/03-api.md): all endpoints. Interactive version at `/api/docs` in development
- [Matching engine](docs/04-matching-engine.md): formulas, measurements, limits, fairness
- [Deployment](docs/05-deployment.md): settings, HTTPS, backups, updates
- [Changelog](CHANGELOG.md)

## License

[GNU Affero General Public License, version 3](LICENSE) (AGPL-3.0). You may use, change and share this project. If you
share it, or let others use a changed version over a network, you must offer them its source code under the
same license.

PyMuPDF, which reads the PDF files, is under the AGPL-3.0 or a commercial license from Artifex.
