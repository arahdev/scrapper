FROM python:3.12.13-slim-trixie@sha256:423ed6ab25b1921a477529254bfeeabf5855151dc2c3141699a1bfc852199fbf

WORKDIR /app

COPY services/instagram-worker/pyproject.toml ./
COPY services/instagram-worker/constraints.txt ./
COPY services/instagram-worker/app ./app
COPY packages ./packages

RUN pip install --no-cache-dir -c constraints.txt . \
    && python -m playwright install --with-deps chromium

EXPOSE 8010

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8010"]
