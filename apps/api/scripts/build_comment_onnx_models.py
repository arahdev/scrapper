from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from argparse import ArgumentParser
from pathlib import Path
from typing import Any

SENTIMENT_REPO = "tyqiangz/indobert-lite-large-p2-smsa"
SENTIMENT_REVISION = os.getenv(
    "COMMENT_SENTIMENT_MODEL_REVISION",
    "f6ce5bf41dddc95b653551dae711fbc1ddf7eee2",
)
EMOTION_REPO = "celine/emotion-detection_indobenchmark-indobert-lite-base-p1"
EMOTION_REVISION = os.getenv(
    "COMMENT_EMOTION_MODEL_REVISION",
    "bf6185ac0d280b90af6d6eac20881a554bed55e4",
)

SENTIMENT_SOURCE_FILES = [
    "model.safetensors",
    "config.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "vocab.txt",
]
EMOTION_SOURCE_FILES = [
    "tf_model.h5",
    "config.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "vocab.txt",
]
TOKENIZER_FILES = [
    "config.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "vocab.txt",
]
OPTIONAL_TOKENIZER_FILES = [
    "added_tokens.json",
    "spiece.model",
    "tokenizer.json",
]
EMOTION_OPTIONAL_TOKENIZER_FILES = [
    "added_tokens.json",
    "tokenizer.json",
]

SENTIMENT_LABELS = {0: "positive", 1: "neutral", 2: "negative"}
EMOTION_LABELS = {0: "anger", 1: "fear", 2: "sadness", 3: "joy"}


def main() -> None:
    parser = ArgumentParser(description="Build comment enrichment ONNX INT8 artifacts.")
    parser.add_argument("model", choices=["sentiment", "emotion"], help="Model artifact to build.")
    args = parser.parse_args()

    work_dir = Path(os.getenv("COMMENT_MODEL_BUILD_WORKDIR", "/tmp/comment-model-build"))
    sentiment_source = work_dir / "comment-sentiment-source"
    sentiment_onnx = work_dir / "comment-sentiment-onnx"
    emotion_source = work_dir / "comment-emotion-source"
    emotion_pytorch = work_dir / "comment-emotion-pytorch"
    emotion_onnx = work_dir / "comment-emotion-onnx"
    sentiment_output = Path(os.getenv("COMMENT_SENTIMENT_OUTPUT_DIR", "/models/comment-sentiment"))
    emotion_output = Path(os.getenv("COMMENT_EMOTION_OUTPUT_DIR", "/models/comment-emotion"))

    if args.model == "sentiment":
        for path in [sentiment_source, sentiment_onnx]:
            _reset_dir(path)
        _reset_dir(sentiment_output)
        _build_sentiment(
            source_dir=sentiment_source,
            onnx_dir=sentiment_onnx,
            output_dir=sentiment_output,
        )
        return

    for path in [emotion_source, emotion_pytorch, emotion_onnx]:
        _reset_dir(path)
    _reset_dir(emotion_output)
    _build_emotion(
        source_dir=emotion_source,
        pytorch_dir=emotion_pytorch,
        onnx_dir=emotion_onnx,
        output_dir=emotion_output,
    )


def _build_sentiment(*, source_dir: Path, onnx_dir: Path, output_dir: Path) -> None:
    _download_snapshot(
        repo_id=SENTIMENT_REPO,
        revision=SENTIMENT_REVISION,
        files=SENTIMENT_SOURCE_FILES,
        target_dir=source_dir,
    )
    _validate_config_labels(source_dir / "config.json", SENTIMENT_LABELS, "sentiment")
    _export_onnx(source_dir, onnx_dir)
    _finalize_model(
        source_dir=source_dir,
        onnx_dir=onnx_dir,
        output_dir=output_dir,
        expected_labels=SENTIMENT_LABELS,
        expected_classes=3,
        model_kind="sentiment",
    )


def _build_emotion(*, source_dir: Path, pytorch_dir: Path, onnx_dir: Path, output_dir: Path) -> None:
    _download_snapshot(
        repo_id=EMOTION_REPO,
        revision=EMOTION_REVISION,
        files=EMOTION_SOURCE_FILES,
        target_dir=source_dir,
        optional_files=EMOTION_OPTIONAL_TOKENIZER_FILES,
    )
    _validate_config_labels(source_dir / "config.json", EMOTION_LABELS, "emotion")
    _convert_tf_sequence_classifier(source_dir, pytorch_dir)
    _export_onnx(pytorch_dir, onnx_dir)
    _finalize_model(
        source_dir=pytorch_dir,
        onnx_dir=onnx_dir,
        output_dir=output_dir,
        expected_labels=EMOTION_LABELS,
        expected_classes=4,
        model_kind="emotion",
        tokenizer_kind="bert",
    )


def _download_snapshot(
    *,
    repo_id: str,
    revision: str,
    files: list[str],
    target_dir: Path,
    optional_files: list[str] | None = None,
) -> None:
    from huggingface_hub import snapshot_download

    print(f"[comment-model-build] downloading repo={repo_id} revision={revision}", flush=True)
    snapshot_download(
        repo_id=repo_id,
        revision=revision,
        allow_patterns=files + (optional_files or OPTIONAL_TOKENIZER_FILES),
        local_dir=str(target_dir),
    )
    for file_name in files:
        _require_file(target_dir / file_name)


def _convert_tf_sequence_classifier(source_dir: Path, output_dir: Path) -> None:
    print(f"[comment-model-build] converting TensorFlow model to PyTorch: {source_dir}", flush=True)
    from transformers import AlbertConfig, AlbertForSequenceClassification

    _require_file(source_dir / "vocab.txt")
    config = AlbertConfig.from_pretrained(str(source_dir), local_files_only=True)
    model = AlbertForSequenceClassification.from_pretrained(
        str(source_dir),
        config=config,
        from_tf=True,
        local_files_only=True,
    )
    tokenizer = _load_bert_tokenizer(source_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(output_dir), safe_serialization=True)
    tokenizer.save_pretrained(str(output_dir))


def _export_onnx(source_dir: Path, output_dir: Path) -> None:
    print(f"[comment-model-build] exporting ONNX: {source_dir}", flush=True)
    command = [
        sys.executable,
        "-m",
        "optimum.exporters.onnx",
        "--model",
        str(source_dir),
        "--task",
        "text-classification",
        str(output_dir),
    ]
    subprocess.run(command, check=True)
    _find_onnx_file(output_dir)


def _finalize_model(
    *,
    source_dir: Path,
    onnx_dir: Path,
    output_dir: Path,
    expected_labels: dict[int, str],
    expected_classes: int,
    model_kind: str,
    tokenizer_kind: str = "auto",
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for file_name in TOKENIZER_FILES:
        shutil.copy2(source_dir / file_name, output_dir / file_name)
    for file_name in OPTIONAL_TOKENIZER_FILES:
        source_file = source_dir / file_name
        if source_file.exists():
            shutil.copy2(source_file, output_dir / file_name)
    _validate_config_labels(output_dir / "config.json", expected_labels, model_kind)

    fp32_model = _find_onnx_file(onnx_dir)
    quantized_model = output_dir / "model-int8.onnx"
    _quantize_dynamic(fp32_model, quantized_model)
    _require_file(quantized_model)
    _validate_onnx_inference(
        model_path=quantized_model,
        tokenizer_dir=output_dir,
        expected_classes=expected_classes,
        model_kind=model_kind,
        tokenizer_kind=tokenizer_kind,
    )


def _quantize_dynamic(input_model: Path, output_model: Path) -> None:
    print(f"[comment-model-build] quantizing INT8: {input_model}", flush=True)
    from onnxruntime.quantization import QuantType, quantize_dynamic

    quantize_dynamic(
        model_input=str(input_model),
        model_output=str(output_model),
        weight_type=QuantType.QInt8,
    )


def _validate_onnx_inference(
    *,
    model_path: Path,
    tokenizer_dir: Path,
    expected_classes: int,
    model_kind: str,
    tokenizer_kind: str = "auto",
) -> None:
    print(f"[comment-model-build] validating ONNX inference: {model_kind}", flush=True)
    import onnxruntime as ort

    tokenizer = _load_tokenizer(tokenizer_dir, tokenizer_kind=tokenizer_kind)
    session_options = ort.SessionOptions()
    session_options.intra_op_num_threads = 1
    session_options.inter_op_num_threads = 1
    session = ort.InferenceSession(
        str(model_path),
        sess_options=session_options,
        providers=["CPUExecutionProvider"],
    )
    input_names = [item.name for item in session.get_inputs()]
    encoded = tokenizer(
        ["uji komentar"],
        padding=True,
        truncation=True,
        max_length=128,
        return_tensors="np",
    )
    inputs = {name: encoded[name] for name in input_names if name in encoded}
    missing = sorted(set(input_names) - set(inputs))
    if missing:
        raise RuntimeError(f"{model_kind} ONNX validation missing inputs: {missing}")
    logits = session.run(None, inputs)[0]
    shape = getattr(logits, "shape", None)
    if shape is None or len(shape) < 2 or int(shape[-1]) != expected_classes:
        raise RuntimeError(f"{model_kind} ONNX output shape invalid: {shape}")


def _load_tokenizer(tokenizer_dir: Path, *, tokenizer_kind: str):
    if tokenizer_kind == "bert":
        return _load_bert_tokenizer(tokenizer_dir)
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(str(tokenizer_dir), local_files_only=True)


def _load_bert_tokenizer(tokenizer_dir: Path):
    _require_file(tokenizer_dir / "vocab.txt")
    from transformers import BertTokenizer, BertTokenizerFast

    try:
        return BertTokenizerFast.from_pretrained(str(tokenizer_dir), local_files_only=True)
    except Exception as exc:
        print(
            f"[comment-model-build] BertTokenizerFast failed, falling back to BertTokenizer: {exc}",
            flush=True,
        )
        return BertTokenizer.from_pretrained(str(tokenizer_dir), local_files_only=True)


def _validate_config_labels(config_path: Path, expected_labels: dict[int, str], model_kind: str) -> None:
    with config_path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    candidates = _candidate_label_mappings(config)
    for mapping in candidates:
        normalized = {index: _normalize_label(label) for index, label in mapping.items()}
        if all(normalized.get(index) == label for index, label in expected_labels.items()):
            return
    observed = "; ".join(
        ", ".join(f"{index}={label}" for index, label in sorted(mapping.items()))
        for mapping in candidates
    )
    expected = ", ".join(f"{index}={label}" for index, label in sorted(expected_labels.items()))
    raise RuntimeError(
        f"{model_kind} config label mapping invalid. Expected {expected}; observed {observed or 'empty'}."
    )


def _candidate_label_mappings(config: dict[str, Any]) -> list[dict[int, str]]:
    candidates: list[dict[int, str]] = []
    id2label = config.get("id2label")
    if isinstance(id2label, dict):
        mapping = {
            int(index): str(label)
            for index, label in id2label.items()
            if str(index).isdigit()
        }
        if mapping:
            candidates.append(mapping)
    label2id = config.get("label2id")
    if isinstance(label2id, dict):
        mapping = {
            int(index): str(label)
            for label, index in label2id.items()
            if str(index).isdigit()
        }
        if mapping:
            candidates.append(mapping)
    return candidates


def _find_onnx_file(path: Path) -> Path:
    candidates = sorted(path.rglob("*.onnx"), key=lambda item: item.stat().st_size, reverse=True)
    if not candidates:
        raise RuntimeError(f"ONNX model tidak ditemukan di {path}")
    return candidates[0]


def _require_file(path: Path) -> None:
    if not path.exists() or not path.is_file() or path.stat().st_size <= 0:
        raise RuntimeError(f"File model wajib tidak tersedia atau kosong: {path}")


def _reset_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def _normalize_label(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(label).strip().lower())


if __name__ == "__main__":
    main()
