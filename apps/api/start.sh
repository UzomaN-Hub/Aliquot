#!/bin/sh
# How the API container starts (decision 050).
#
# Staging runs on one free Render instance, so the background worker (PDFs, alert
# escalation, outbox) runs inside the same container, beside the API. Production runs
# the worker as its own always-on service (Stage 15) and starts only the API here.
set -e

if [ "$ENVIRONMENT" = "staging" ] && [ -n "$REDIS_URL" ]; then
  # Both processes share this folder for stored PDFs. It is wiped on every deploy,
  # which is fine for staging (production stores PDFs in Cloudflare R2).
  export STORAGE_DIR="${STORAGE_DIR:-/tmp/aliquot-storage}"
  # One process, one task at a time, with Beat inside it: small enough for 512 MB.
  celery -A app.workers worker -B --pool=solo --loglevel=warning \
    --schedule /tmp/celerybeat-schedule &
fi

exec fastapi run --host 0.0.0.0 --port "${PORT:-8000}"
