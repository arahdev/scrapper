FROM python:3.12.13-slim-trixie@sha256:423ed6ab25b1921a477529254bfeeabf5855151dc2c3141699a1bfc852199fbf AS comment-model-builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    HF_HOME=/models/hf-cache \
    SENTENCE_TRANSFORMERS_HOME=/models/sentence-transformers

WORKDIR /build

ARG COMMENT_SENTIMENT_MODEL_REVISION=f6ce5bf41dddc95b653551dae711fbc1ddf7eee2
ARG COMMENT_EMOTION_MODEL_REVISION=bf6185ac0d280b90af6d6eac20881a554bed55e4
ARG COMMENT_EMBEDDING_MODEL=intfloat/multilingual-e5-small

ENV COMMENT_SENTIMENT_MODEL_REVISION=${COMMENT_SENTIMENT_MODEL_REVISION} \
    COMMENT_EMOTION_MODEL_REVISION=${COMMENT_EMOTION_MODEL_REVISION} \
    COMMENT_EMBEDDING_MODEL=${COMMENT_EMBEDDING_MODEL}

COPY apps/api/scripts ./scripts

RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir \
    "huggingface-hub==0.36.0" \
    "onnx>=1.16,<2.0" \
    "onnxruntime>=1.20,<2.0" \
    "optimum[onnxruntime]>=1.23,<2.0" \
    "safetensors==0.7.0" \
    "sentence-transformers==5.1.2" \
    "sentencepiece>=0.2,<0.3" \
    "tensorflow-cpu>=2.17,<3.0" \
    "tf-keras>=2.17,<3.0" \
    "tokenizers==0.22.1" \
    "transformers==4.57.3"
RUN python scripts/build_comment_onnx_models.py
RUN python scripts/cache_sentence_transformer_model.py

FROM python:3.12.13-slim-trixie@sha256:423ed6ab25b1921a477529254bfeeabf5855151dc2c3141699a1bfc852199fbf

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/models/hf-cache \
    SENTENCE_TRANSFORMERS_HOME=/models/sentence-transformers \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    COMMENT_SENTIMENT_PROVIDER=onnx \
    COMMENT_SENTIMENT_MODEL=tyqiangz/indobert-lite-large-p2-smsa \
    COMMENT_SENTIMENT_MODEL_REVISION=f6ce5bf41dddc95b653551dae711fbc1ddf7eee2 \
    COMMENT_SENTIMENT_ONNX_MODEL_PATH=/models/comment-sentiment/model-int8.onnx \
    COMMENT_SENTIMENT_TOKENIZER_NAME=/models/comment-sentiment \
    COMMENT_SENTIMENT_MAX_LENGTH=128 \
    COMMENT_EMOTION_PROVIDER=onnx \
    COMMENT_EMOTION_MODEL=celine/emotion-detection_indobenchmark-indobert-lite-base-p1 \
    COMMENT_EMOTION_MODEL_REVISION=bf6185ac0d280b90af6d6eac20881a554bed55e4 \
    COMMENT_EMOTION_ONNX_MODEL_PATH=/models/comment-emotion/model-int8.onnx \
    COMMENT_EMOTION_TOKENIZER_NAME=/models/comment-emotion \
    COMMENT_EMOTION_MAX_LENGTH=128 \
    COMMENT_EMOTION_NEUTRAL_THRESHOLD=0.60

WORKDIR /app

COPY --from=comment-model-builder /models/comment-sentiment /models/comment-sentiment
COPY --from=comment-model-builder /models/comment-emotion /models/comment-emotion
COPY --from=comment-model-builder /models/hf-cache /models/hf-cache
COPY --from=comment-model-builder /models/sentence-transformers /models/sentence-transformers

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
