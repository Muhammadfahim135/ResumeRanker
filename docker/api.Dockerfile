# Build context: the project root.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv/backend

COPY backend/requirements.txt backend/constraints.txt ./
# The CPU build of PyTorch first: the default Linux build brings several gigabytes of GPU libraries.
RUN pip install "$(grep '^torch==' constraints.txt)" --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements.txt -c constraints.txt

# Language data and the embedding model are part of the image, so a container starts without internet access.
COPY backend/manage.py ./
COPY backend/app ./app
RUN DATABASE_URL=postgresql://build SECRET_KEY=only-used-while-building-the-image python manage.py models
ENV HF_HUB_OFFLINE=1 HOME=/tmp

COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/scripts ./scripts
COPY sample_data /srv/sample_data
COPY docker/api-start.sh /usr/local/bin/api-start

RUN chmod +x /usr/local/bin/api-start && useradd --system --uid 10001 app && mkdir -p var && chown app var
USER app
VOLUME /srv/backend/var
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=5 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
CMD ["api-start"]
