FROM python:3.12.13-slim-trixie@sha256:423ed6ab25b1921a477529254bfeeabf5855151dc2c3141699a1bfc852199fbf AS sentiment-model-builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_DISABLE_TELEMETRY=1

WORKDIR /build

ARG COMMENT_SENTIMENT_MODEL_REVISION=f6ce5bf41dddc95b653551dae711fbc1ddf7eee2

ENV COMMENT_SENTIMENT_MODEL_REVISION=${COMMENT_SENTIMENT_MODEL_REVISION}

COPY apps/api/scripts ./scripts

RUN pip install --no-cache-dir torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
# Optimum 1.23.3 ONNX exporter requires Transformers <4.47; keep builder pins isolated from runtime.
RUN pip install --no-cache-dir \
    "huggingface-hub==0.36.0" \
    "numpy==1.26.4" \
    "onnx==1.17.0" \
    "onnxruntime==1.20.1" \
    "optimum==1.23.3" \
    "safetensors==0.4.5" \
    "sentencepiece==0.2.0" \
    "tokenizers==0.20.3" \
    "transformers==4.46.3"
RUN python scripts/build_comment_onnx_models.py sentiment

FROM python:3.12.13-slim-trixie@sha256:423ed6ab25b1921a477529254bfeeabf5855151dc2c3141699a1bfc852199fbf AS emotion-model-builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    TF_USE_LEGACY_KERAS=1

WORKDIR /build

ARG COMMENT_EMOTION_MODEL_REVISION=bf6185ac0d280b90af6d6eac20881a554bed55e4

ENV COMMENT_EMOTION_MODEL_REVISION=${COMMENT_EMOTION_MODEL_REVISION}

COPY apps/api/scripts ./scripts

RUN pip install --no-cache-dir torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
# TensorFlow is only needed here to load the emotion tf_model.h5 before PyTorch ONNX export.
RUN pip install --no-cache-dir \
    "h5py==3.12.1" \
    "huggingface-hub==0.36.0" \
    "numpy==1.26.4" \
    "onnx==1.17.0" \
    "onnxruntime==1.20.1" \
    "optimum==1.23.3" \
    "safetensors==0.4.5" \
    "sentencepiece==0.2.0" \
    "tensorflow-cpu==2.18.0" \
    "tokenizers==0.20.3" \
    "transformers==4.46.3"
# tf-keras depends on the full tensorflow package; install it without deps over tensorflow-cpu.
RUN pip install --no-cache-dir --no-deps "tf-keras==2.18.0"
RUN python scripts/build_comment_onnx_models.py emotion

FROM python:3.12.13-slim-trixie@sha256:423ed6ab25b1921a477529254bfeeabf5855151dc2c3141699a1bfc852199fbf

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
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

COPY --from=sentiment-model-builder /models/comment-sentiment /models/comment-sentiment
COPY --from=emotion-model-builder /models/comment-emotion /models/comment-emotion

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
