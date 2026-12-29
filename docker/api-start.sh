#!/bin/sh
# Brings the database up to date, creates the first admin if one is configured, then serves the API.
set -e
python manage.py migrate
python manage.py admin
# One process: background work, rate limits and the loaded language models live in it.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-server-header
