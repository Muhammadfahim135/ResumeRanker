# Changelog

## Unreleased

- The assistant understands "my newest job". It used to ask which job was meant, or answered about another one.

## 2.2.0 (29 December 2026)

An upgrade of the existing application. The [assessment](docs/01-audit-and-roadmap.md) lists what was found first.
After updating, run `python manage.py migrate` in `backend/`. It adds indexes and changes no data. Scores
from version 2.1 are marked "out of date" until the screening runs again.

### Resumes
- Plain text resumes, next to PDF and Word.
- Files are read in a separate process with a time limit, so a damaged file cannot stop the API.
- OCR of pages with an extreme size no longer asks for gigabytes of memory.
- More layouts are read correctly: decorated and combined headings, employers on a line of their own, periods inside bullets, more job titles and degree names.
- A very long link, phone number or paragraph no longer makes a resume fail.
- Cleaning text and detecting columns take time in proportion to the length of the text, not its square.

### Matching
- A required skill that is only in a list earns 70% of the points of one shown in a role, project or certificate. The explanation says which are which.
- The ranking methods are measured on labelled data: `python -m evaluation.ranking`. Default weights did not change, because the measurements gave no reason to.
- Comparing keywords takes about 40% less time, with the same results.
- Search by meaning finds results for small accounts that share a server with large ones.

### Web app
- Ranking: skills found, relevant years and education in the table, reasons in place, sorting by column, and filters for skill, years and education.
- Jobs can be filled in from a pasted advert.
- Uploads show progress, can be cancelled, and can be tried again. A damaged or renamed file gets its own message.
- Candidate page: strengths and gaps at the top.
- Dashboard: resumes read, and the distribution of scores.
- Dark theme.
- Tables fit small screens: less important columns are hidden instead of cut off.
- Reaching the request limit no longer shows the sign-in page to someone who is signed in.

### Security and privacy
- Reports leave out email, phone and location unless someone includes them.
- Logs no longer contain resume text, search words or database values.
- Failed sign-ins are limited per account as well as per address.
- The API limits the size of every request, and accepts an upload only from someone signed in.
- Production requires `FILE_ENCRYPTION_KEY` and HTTPS, and does not publish the API documentation by default.

### Project
- Indexes on foreign keys that had none (migration `0002`).
- License: AGPL-3.0.
- Checks on GitHub for every push, benchmarks, and an evaluation of the parser.

## 2.1.0 and earlier

Accounts and roles, resume parsing with OCR, five-signal matching, comparison, interview questions, resume
improvement, assistant, analytics, reports and Docker files.
