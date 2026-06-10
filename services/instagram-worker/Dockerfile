FROM python:3.12-slim

WORKDIR /app

COPY services/instagram-worker/pyproject.toml ./
RUN pip install --no-cache-dir .

COPY services/instagram-worker/app ./app
COPY packages ./packages

EXPOSE 8010

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8010"]
