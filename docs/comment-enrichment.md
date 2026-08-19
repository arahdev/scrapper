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

Job 3 keeps responsibility for comment crawl eligibility such as `comments_enabled`, minimum comment count, and max crawl target. Job 6 only processes existing comments with non-empty `comment_text`.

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

Sentiment is provider-based. The default provider is import-safe for local development:

```env
COMMENT_SENTIMENT_PROVIDER=lexicon
```

For ONNX Runtime CPU production inference, install the `comment-enrichment` extra and configure:

```env
COMMENT_SENTIMENT_PROVIDER=onnx
COMMENT_SENTIMENT_MODEL=indobert-lite-sentiment-onnx
COMMENT_SENTIMENT_ONNX_MODEL_PATH=/models/comment-sentiment/model-int8.onnx
COMMENT_SENTIMENT_TOKENIZER_NAME=indobenchmark/indobert-lite-base-p1
```

Emotion is a separate provider and does not call an LLM.
