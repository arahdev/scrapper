# Comment Enrichment

Job 6 enriches raw `social_comments` globally per platform after comment crawl has stored rows. It is not scoped per target account or per content item.

## Flow

```text
Job 3 Crawl Comment
  -> social_comments
  -> Job 6 Comment Enrichment
  -> sentiment
  -> emotion
  -> embedding
  -> social_comment_enrichments
```

Job 3 keeps responsibility for comment crawl eligibility such as `comments_enabled`, minimum comment count, and max crawl target. It also skips rows whose `comment_text` is empty, null, or whitespace-only. Job 6 only processes existing comments with non-empty `comment_text`.

For the Admin `Content Management` dashboard mapping of `Comment Crawl` and `Comment AI` labels, see `docs/content-ai-issue-data.md`, section `Kolom comment di Content Management`.

## Auto Pipeline

When `PIPELINE_COMMENT_ENRICHMENT_ENABLED=true`, automatic cycles dispatch Job 6 after Job 5 succeeds:

```text
Job 4 Content Enrichment
  -> Job 5 Issue Detection
  -> Job 6 Comment Enrichment
```

If `PIPELINE_ISSUE_DETECTION_ENABLED=false`, Job 6 can run after Job 4 succeeds.

The pipeline creates one global `pipeline_runs` row:

```text
job_type = comment_enrichment
target_account_id = null
target_account = Global Comment Enrichment
```

The detailed Job 6 audit/progress row is stored in `comment_enrichment_jobs`.

## Manual API

Admin endpoints:

```text
GET  /comment-enrichment/status
GET  /comment-enrichment/statistics
POST /comment-enrichment/run
POST /comment-enrichment/force-reprocess
POST /comment-enrichment/retry-failed
```

All endpoints enqueue the same Celery service used by the auto pipeline. Controllers do not run inference directly.

## Tables

`social_comment_enrichments` stores one row per comment. Each step has independent status:

```text
PENDING
PROCESSING
DONE
FAILED
```

This allows a later run to retry only the failed step, for example:

```text
sentiment_status = DONE
emotion_status = FAILED
embedding_status = DONE
```

`comment_enrichment_jobs` stores global job progress and has a partial unique index preventing more than one queued/running Job 6 at a time.

## Configuration

```env
PIPELINE_COMMENT_ENRICHMENT_ENABLED=true
COMMENT_ENRICH_MAX_ITEMS_PER_CYCLE=300
COMMENT_ENRICH_SENTIMENT_ENABLED=true
COMMENT_ENRICH_EMOTION_ENABLED=true
COMMENT_ENRICH_EMBEDDING_ENABLED=true
COMMENT_SENTIMENT_BATCH_SIZE=16
COMMENT_EMOTION_BATCH_SIZE=16
COMMENT_EMBEDDING_BATCH_SIZE=16
COMMENT_ENRICH_CONCURRENCY=1
```

Embeddings reuse the E5 CPU model:

```env
COMMENT_EMBEDDING_MODEL=intfloat/multilingual-e5-small
COMMENT_EMBEDDING_VERSION=comment-embedding-v1
```

Production inference uses local ONNX artifacts prepared during `docker build`:

```env
COMMENT_ENRICHMENT_VERSION=comment-enrichment-v2
COMMENT_SENTIMENT_PROVIDER=onnx
COMMENT_SENTIMENT_MODEL=tyqiangz/indobert-lite-large-p2-smsa
COMMENT_SENTIMENT_MODEL_REVISION=f6ce5bf41dddc95b653551dae711fbc1ddf7eee2
COMMENT_SENTIMENT_ONNX_MODEL_PATH=/models/comment-sentiment/model-int8.onnx
COMMENT_SENTIMENT_TOKENIZER_NAME=/models/comment-sentiment
COMMENT_SENTIMENT_MAX_LENGTH=128
COMMENT_EMOTION_PROVIDER=onnx
COMMENT_EMOTION_MODEL=celine/emotion-detection_indobenchmark-indobert-lite-base-p1
COMMENT_EMOTION_MODEL_REVISION=bf6185ac0d280b90af6d6eac20881a554bed55e4
COMMENT_EMOTION_ONNX_MODEL_PATH=/models/comment-emotion/model-int8.onnx
COMMENT_EMOTION_TOKENIZER_NAME=/models/comment-emotion
COMMENT_EMOTION_MAX_LENGTH=128
COMMENT_EMOTION_NEUTRAL_THRESHOLD=0.60
```

The Docker model builder downloads pinned source models from Hugging Face, exports text classification ONNX, validates local `config.json` labels, applies dynamic INT8 quantization, and copies final artifacts into the runtime image:

```text
/models/comment-sentiment/model-int8.onnx
/models/comment-emotion/model-int8.onnx
```

Runtime providers always use local tokenizer/model paths with `local_files_only=True`. Missing or corrupt files fail the step and do not fallback to lexicon or remote download.

Sentiment labels are verified from local config and mapped as:

```text
0 = POSITIVE
1 = NEUTRAL
2 = NEGATIVE
```

Emotion native labels are verified from local config and mapped as:

```text
0 = ANGER
1 = FEAR
2 = SADNESS
3 = JOY
```

`NEUTRAL` emotion is synthetic: if the best native emotion probability is below `COMMENT_EMOTION_NEUTRAL_THRESHOLD`, Job 6 stores `NEUTRAL` with the raw model confidence in `emotion_score`.

## Runtime Lifecycle

Job 6 keeps one heavy inference model active at a time:

```text
select comments
  -> load sentiment ONNX
  -> process all selected sentiment batches
  -> release sentiment session/tokenizer
  -> load emotion ONNX
  -> process all selected emotion batches
  -> release emotion session/tokenizer
  -> load/reuse existing E5 embedding helper
```

Manual run, retry failed, and force reprocess keep the existing per-step behavior. If a manual run selects only sentiment, emotion and embedding providers are not initialized.
