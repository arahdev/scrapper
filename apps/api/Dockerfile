FROM python:3.12.13-slim-trixie@sha256:423ed6ab25b1921a477529254bfeeabf5855151dc2c3141699a1bfc852199fbf

WORKDIR /app

COPY apps/api/pyproject.toml ./
COPY apps/api/constraints.txt ./
COPY apps/api/constraints.issue-detection-cpu.txt ./
COPY apps/api/alembic.ini ./
COPY apps/api/alembic ./alembic
COPY apps/api/app ./app

RUN pip install --no-cache-dir -c constraints.txt . \
    && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -e ".[issue-detection,comment-enrichment]" -c constraints.issue-detection-cpu.txt

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
