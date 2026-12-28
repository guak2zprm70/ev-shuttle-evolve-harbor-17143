FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /workspace

COPY environment/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY environment /workspace/environment
COPY tests /workspace/tests
COPY solution /workspace/solution
COPY audit /workspace/audit
COPY milestones /workspace/milestones
COPY checkpoints /workspace/checkpoints
COPY instruction.md task.yaml LICENSE LICENSE_AND_PROVENANCE.md /workspace/

CMD ["bash", "audit/verify_all.sh"]
