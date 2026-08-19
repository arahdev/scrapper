from __future__ import annotations

import os


def main() -> None:
    model_name = os.getenv("COMMENT_EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
    print(f"[comment-model-build] caching sentence-transformer model={model_name}", flush=True)
    from sentence_transformers import SentenceTransformer

    SentenceTransformer(model_name, device="cpu")


if __name__ == "__main__":
    main()
