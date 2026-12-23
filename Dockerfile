FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PORT=8080 APP_SERVICE=flask
WORKDIR /srv/app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt 'gunicorn>=23,<25'

COPY app/ app/
COPY newsroom/ newsroom/
COPY templates/ templates/
COPY assets/ assets/
COPY elder-road/ elder-road/
COPY data/ data/
COPY seoul-traffic-demo.html newsroom.html newsroom-board.html media-library.html ./

# Source archives may contain owner-only files (e.g. Cloud Shell umask 077).
# Keep root ownership while granting only the runtime group read/traverse access.
RUN useradd --no-create-home --uid 10001 appuser \
    && chgrp -R appuser /srv/app \
    && chmod -R g=rX /srv/app
USER appuser

CMD ["sh", "-c", "case \"$APP_SERVICE\" in flask) exec gunicorn --bind 0.0.0.0:\"$PORT\" --workers 1 --threads 8 --timeout 120 app.flask_app:app ;; api) exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" ;; *) echo 'Unknown APP_SERVICE' >&2; exit 2 ;; esac"]
