FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /workspace

COPY environment/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY environment /workspace/environment
COPY instruction.md task.yaml LICENSE LICENSE_AND_PROVENANCE.md /workspace/

WORKDIR /workspace/environment
CMD ["python3", "-m", "app.seed_city"]
