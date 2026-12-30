FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /workspace

COPY requirements.lock /workspace/requirements.lock
RUN pip install --no-cache-dir -r requirements.lock

COPY environment/app /workspace/environment/app
COPY environment/db/init /workspace/environment/db/init
COPY environment/fixtures /workspace/environment/fixtures
COPY instruction.md /workspace/instruction.md

WORKDIR /workspace/environment
EXPOSE 8080
CMD ["python3", "-B", "-m", "app.main"]
