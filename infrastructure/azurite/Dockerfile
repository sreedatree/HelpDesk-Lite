FROM python:3.14-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN groupadd --system smoke && useradd --system --gid smoke --no-create-home smoke
COPY requirements.lock ./
RUN python -m pip install --no-cache-dir -r requirements.lock
COPY --chown=smoke:smoke storage_probe.py ./
USER smoke
CMD ["python", "storage_probe.py"]
