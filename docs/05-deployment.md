# Deployment

## Before real applicants use it

1. Set `ENVIRONMENT=production` and `FILE_ENCRYPTION_KEY`, and serve it over HTTPS. The app refuses to start without the key, or with a public address without `https://`.
2. Use new secrets made for this server. Never copy a development `.env`.
3. Connect a mail server and set `REQUIRE_EMAIL_VERIFICATION=true`.
4. Create the administrator with `FIRST_ADMIN_EMAIL` and `FIRST_ADMIN_PASSWORD`. Remove both lines afterwards.
5. In the admin settings, turn off open registration if only your team should have recruiter accounts.
6. Set up backups of the database, the files **and** `FILE_ENCRYPTION_KEY`.
7. Decide how long you keep applications, tell applicants, and check local rules on automated screening.

## Docker Compose

Three containers: `db` (PostgreSQL 16 with pgvector), `api`, and `web` (nginx, which serves the app and
passes `/api` on). Only `web` is reachable from outside, on port 8080.

```
python backend/manage.py env
docker compose up --build -d
docker compose logs -f api
```

The API applies database migrations and creates the first administrator each time it starts. The image
contains the language models, so it needs no internet access. Expect an image of roughly 2 GB
(estimated). The API used about 0.8 GB of memory in tests; allow 2 GB.

| Task | Command |
|---|---|
| Load the sample data (not in production) | `docker compose exec api python manage.py demo` |
| Use another port | `WEB_PORT=80` in `.env` |
| Catch outgoing mail for testing | `docker compose --profile mail up`, with `SMTP_HOST=mail`, `SMTP_PORT=1025` and `SMTP_USE_TLS=false` in `.env`. Read it at <http://localhost:8025> |
| Update | `git pull`, then `docker compose up --build -d` |
| Stop | `docker compose down`. Adding `-v` **deletes all data** |

**Not yet run in Docker.** GitHub builds both images, but the development computer had no Docker to start them.
See [what was checked](#what-was-checked).

### HTTPS

Put a reverse proxy that handles certificates in front, for example Caddy:

```
resumes.example.com {
  reverse_proxy localhost:8080
}
```

Then set `DOCKER_APP_URL=https://resumes.example.com` in `.env`. Cookies become HTTPS-only and links in mail
use this address. Also:

- Publish the port only to the proxy: `WEB_PORT=127.0.0.1:8080`.
- Tell nginx to trust the proxy, or all visitors share one rate limit. Add to `docker/nginx.conf`, inside `server`, with the address your proxy connects from:

```
set_real_ip_from 172.16.0.0/12;
real_ip_header X-Forwarded-For;
```

## Without Docker

1. PostgreSQL 15 or later with pgvector 0.8 or later, and a database whose owner may create extensions.
2. In `backend/`: `pip install -r requirements.txt -c constraints.txt`, then `python manage.py models` and `python manage.py migrate`.
3. Run `uvicorn app.main:app --host 127.0.0.1 --port 8000` as a service.
4. In `frontend/`: `npm ci` and `npm run build`. Serve `frontend/dist` with a web server that sends `/api` to port 8000 and every unknown path to `index.html`. `docker/nginx.conf` is a working example, including the security headers.

`python dev.py` is for development only.

## Settings

All settings are environment variables or lines in `.env`. `.env.example` lists them.

| Setting | Default | Meaning |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` requires HTTPS and an encryption key, refuses sample data, and hides the API documentation |
| `PUBLIC_APP_URL` | `http://localhost:5173` | Address people use. Used in mail links and to decide on HTTPS-only cookies |
| `CORS_ORIGINS` | local addresses | Other addresses allowed to call the API, separated by commas |
| `SECRET_KEY` | none, required | Signs sessions. Changing it signs everyone out |
| `FILE_ENCRYPTION_KEY` | none | Encrypts stored resumes. Required in production. **If it is lost, the files cannot be opened** |
| `DATABASE_URL` | none, required | Compose sets it for you |
| `POSTGRES_PASSWORD` | none | Used by Compose and the private development database |
| `FIRST_ADMIN_EMAIL`, `FIRST_ADMIN_PASSWORD` | none | First administrator |
| `REQUIRE_EMAIL_VERIFICATION` | `false` | Block sign-in until the address is confirmed |
| `MAX_UPLOAD_MB` | `10` | Largest file. The admin page can change it. For more than 10, raise `client_max_body_size` in nginx too |
| `MAX_FILES_PER_UPLOAD` | `50` | Files in one upload |
| `PROCESSING_WORKERS` | `2` | Resumes read at the same time. Each uses one processor core |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `MAIL_FROM` | none | Mail server. Without one, mail is saved in `var/outbox` |
| `EXTRACTION_TIMEOUT_SECONDS` | `180` | Longest time to read one file |
| `API_DOCS` | empty | Interactive API documentation at `/api/docs`. Empty means on in development and off in production |
| `RATE_LIMIT_ENABLED` | `true` | Limits repeated requests |
| `TRUST_PROXY_HEADERS` | `false` | Take the visitor's address from the proxy. Compose sets it |
| `AI_PROVIDER`, `AI_MODEL`, `AI_API_KEY`, `AI_BASE_URL` | `none` | Optional LLM, see the [README](../README.md#connect-an-llm-optional) |
| `DEMO_PASSWORD` | none | Password of the sample accounts. Leave empty in production |

## Backups

```
docker compose exec -T db pg_dump -U resumeranker -Fc resumeranker > resumeranker.dump
docker compose cp api:/srv/backend/var/storage ./storage-backup
```

Run the first line in a Unix shell or `cmd`; older PowerShell versions damage binary output. To restore
into an empty installation:

```
docker compose exec -T db pg_restore -U resumeranker -d resumeranker --clean --if-exists < resumeranker.dump
docker compose cp ./storage-backup/. api:/srv/backend/var/storage
docker compose exec -u root api chown -R app var
```

Keep `FILE_ENCRYPTION_KEY` with the backup but in a different place. Try a restore before you need one.

## Updating from 2.1

Back up, update the code, then run `python manage.py migrate` (Docker does it at start). The migration adds
indexes only. If production was running without `FILE_ENCRYPTION_KEY`, set one: files stored before stay
readable, and new ones are encrypted. Run the screening of open jobs again to refresh their scores.

## Growing

One API process does everything: requests, reading resumes and rate limits. That suits a team with
thousands of resumes. Uploads wait in the database, and unfinished ones continue after a restart.

Before running several API processes, move rate limits to the proxy and the reading of resumes to a
separate worker: `app/services/processing.py` is the only place that starts it.

## Checks and problems

`GET /api/health` reports the database, embedding model, OCR and LLM setting.

| What you see | Likely reason |
|---|---|
| First scoring after a start is slow | The language models are loading, about half a minute |
| "Not assessed" for Meaning | The embedding model is missing. Run `manage.py models` |
| Scans have no text | OCR data is missing. Run `manage.py models` |
| No mail arrives | No `SMTP_HOST`. Look in `var/outbox` |
| "413" on upload | The proxy's size limit is lower than the upload |
| Everyone is rate-limited together | The proxy's address is used for all, see [HTTPS](#https) |

## What was checked

Version 2.2.0, on Windows 11 with Python 3.12, Node 26, PostgreSQL 16 and pgvector 0.8, on 29 December 2026:

| Check | Result |
|---|---|
| Backend tests, against a real PostgreSQL | 284 passed, no lint errors |
| Web app tests, type check, lint, build | 34 passed, no errors, 3 lint warnings about `form.watch` |
| Update of an existing 2.1 database | Works, all records kept |
| Migrations | Match the models and can be reversed |
| Recruiter workflow in a browser: job from a pasted advert, upload of 9 good and bad files, retry, ranking, filters, comparison, search by meaning, PDF, Excel and CSV export, deletion | Works |
| Every recruiter page at 1280, 768 and 375 pixels, candidate and administrator pages at 1280 and 375 | No page overflow, no script or network errors. On phones, some wide tables scroll inside their box |
| The built web app with the headers from `docker/nginx.conf` | Works, including the PDF preview and dark theme |
| Server log after that workflow | No names, addresses or search words |
| Secrets in files Git would track | None found |
| The workflow on GitHub: backend, web app, and building both Docker images | Passed |
| Known vulnerabilities | npm: none. Python: one in Pillow, see the [assessment](01-audit-and-roadmap.md#6-still-open) |
| [Speed](04-matching-engine.md#speed) with 1,000 people | Measured |

`python dev.py --demo` in an empty folder was last tried with version 2.1, and took 20 minutes.

**Not checked:**

- Running the Docker images together, and nginx itself.
- A real LLM. Only the handling of its answers and failures is tested, with a stand-in.
- A real mail server. Mail was read from `var/outbox`.
- Many users at the same time.
- Accuracy on real resumes, and a review of security or accessibility by an independent person.
