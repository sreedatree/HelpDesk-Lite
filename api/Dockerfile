FROM python:3.14-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN groupadd --system helpdesk && useradd --system --gid helpdesk --no-create-home helpdesk
COPY requirements.txt requirements-dev.lock ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY --chown=helpdesk:helpdesk alembic.ini ./
COPY --chown=helpdesk:helpdesk app ./app
COPY --chown=helpdesk:helpdesk migrations ./migrations
USER helpdesk
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]
