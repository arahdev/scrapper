from __future__ import annotations

import gc
import json
import math
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_EXCESSIVE_WHITESPACE_PATTERN = re.compile(r"\s+")
_REPEATED_LETTER_PATTERN = re.compile(r"([^\W\d_])\1{3,}", re.UNICODE)
_SUPPORTED_INPUT_NAMES = {"input_ids", "attention_mask", "token_type_ids"}


@dataclass(frozen=True)
class ClassificationPrediction:
    label: str
    score: float


def normalize_comment_text(text: str) -> str:
    cleaned = _EXCESSIVE_WHITESPACE_PATTERN.sub(" ", str(text or "")).strip()
    return _REPEATED_LETTER_PATTERN.sub(lambda match: match.group(1) * 3, cleaned)


def validate_expected_labels(
    config_path: str | Path,
    *,
    expected_labels: Mapping[int, str],
    model_kind: str,
) -> dict[int, str]:
    config_file = Path(config_path)
    if not config_file.exists() or not config_file.is_file():
        raise ValueError(f"{model_kind} config.json tidak ditemukan: {config_file}")
    with config_file.open("r", encoding="utf-8") as handle:
        config = json.load(handle)

    expected_normalized = {
        int(index): _normalize_label(label)
        for index, label in expected_labels.items()
    }
    candidates = _candidate_label_mappings(config)
    for _source, mapping in candidates:
        normalized = {
            index: _normalize_label(label)
            for index, label in mapping.items()
        }
        if all(normalized.get(index) == label for index, label in expected_normalized.items()):
            return {int(index): str(label) for index, label in expected_labels.items()}

    expected = ", ".join(f"{index}={label}" for index, label in sorted(expected_labels.items()))
    observed = "; ".join(
        f"{source}: "
        + ", ".join(f"{index}={label}" for index, label in sorted(mapping.items()))
        for source, mapping in candidates
    )
    raise ValueError(
        f"{model_kind} config label mapping tidak sesuai. Expected {expected}; observed {observed or 'empty'}."
    )


def classify_logits(logits: Any, labels: Mapping[int, str]) -> ClassificationPrediction:
    values = [float(value) for value in list(logits)]
    if len(values) != len(labels):
        raise ValueError(f"Output ONNX harus memiliki {len(labels)} class, tetapi menerima {len(values)}.")
    max_value = max(values)
    exp_values = [math.exp(value - max_value) for value in values]
    total = sum(exp_values) or 1.0
    probabilities = [value / total for value in exp_values]
    index = max(range(len(probabilities)), key=lambda item: probabilities[item])
    return ClassificationPrediction(
        label=str(labels[index]),
        score=round(float(probabilities[index]), 4),
    )


class LocalOnnxTextClassifier:
    def __init__(
        self,
        *,
        model_path: str,
        tokenizer_name: str,
        model_kind: str,
        expected_labels: Mapping[int, str],
        max_length: int,
        tokenizer_kind: str = "auto",
    ) -> None:
        self.model_path = Path(model_path)
        self.tokenizer_dir = Path(tokenizer_name)
        self.model_kind = model_kind
        self.max_length = max_length
        self.tokenizer_kind = tokenizer_kind
        self.labels = validate_expected_labels(
            self.tokenizer_dir / "config.json",
            expected_labels=expected_labels,
            model_kind=model_kind,
        )
        self._tokenizer: Any | None = None
        self._session: Any | None = None
        self._input_names: list[str] = []
        self._load()

    def predict(self, texts: list[str]) -> list[ClassificationPrediction]:
        if self._tokenizer is None or self._session is None:
            raise ValueError(f"{self.model_kind} provider sudah di-release.")
        encoded = self._tokenizer(
            [normalize_comment_text(text) for text in texts],
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="np",
        )
        inputs = self._select_inputs(encoded)
        logits = self._session.run(None, inputs)[0]
        self._validate_logits_shape(logits)
        return [classify_logits(row, self.labels) for row in logits]

    def close(self) -> None:
        self._session = None
        self._tokenizer = None
        self._input_names = []
        gc.collect()

    def _load(self) -> None:
        if not self.model_path.exists() or not self.model_path.is_file():
            raise ValueError(f"{self.model_kind} ONNX model tidak ditemukan: {self.model_path}")
        if self.model_path.stat().st_size <= 0:
            raise ValueError(f"{self.model_kind} ONNX model kosong: {self.model_path}")
        if not self.tokenizer_dir.exists() or not self.tokenizer_dir.is_dir():
            raise ValueError(f"{self.model_kind} tokenizer local tidak ditemukan: {self.tokenizer_dir}")
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise ValueError("onnxruntime harus terpasang untuk comment enrichment ONNX.") from exc

        session_options = ort.SessionOptions()
        session_options.intra_op_num_threads = 1
        session_options.inter_op_num_threads = 1
        try:
            session_options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        except AttributeError:
            pass

        load_started = time.perf_counter()
        self._tokenizer = _load_tokenizer(
            self.tokenizer_dir,
            tokenizer_kind=self.tokenizer_kind,
            model_kind=self.model_kind,
        )
        self._session = ort.InferenceSession(
            str(self.model_path),
            sess_options=session_options,
            providers=["CPUExecutionProvider"],
        )
        self._input_names = [item.name for item in self._session.get_inputs()]
        unsupported = sorted(set(self._input_names) - _SUPPORTED_INPUT_NAMES)
        if unsupported:
            raise ValueError(f"{self.model_kind} ONNX input tidak didukung: {unsupported}")
        missing_required = {"input_ids", "attention_mask"} - set(self._input_names)
        if missing_required:
            raise ValueError(f"{self.model_kind} ONNX input wajib hilang: {sorted(missing_required)}")
        self.predict(["uji komentar"])
        self.model_load_ms = round((time.perf_counter() - load_started) * 1000, 2)

    def _select_inputs(self, encoded: Mapping[str, Any]) -> dict[str, Any]:
        missing = [name for name in self._input_names if name not in encoded]
        if missing:
            raise ValueError(f"{self.model_kind} tokenizer tidak menghasilkan input ONNX: {missing}")
        return {name: encoded[name] for name in self._input_names}

    def _validate_logits_shape(self, logits: Any) -> None:
        shape = getattr(logits, "shape", None)
        if shape is None or len(shape) < 2:
            raise ValueError(f"{self.model_kind} ONNX output harus 2D batch/class.")
        output_classes = int(shape[-1])
        expected_classes = len(self.labels)
        if output_classes != expected_classes:
            raise ValueError(
                f"{self.model_kind} ONNX output harus {expected_classes} class, menerima {output_classes}."
            )


def _candidate_label_mappings(config: Mapping[str, Any]) -> list[tuple[str, dict[int, str]]]:
    candidates: list[tuple[str, dict[int, str]]] = []
    id2label = config.get("id2label")
    if isinstance(id2label, Mapping):
        mapping = _mapping_from_id2label(id2label)
        if mapping:
            candidates.append(("id2label", mapping))

    label2id = config.get("label2id")
    if isinstance(label2id, Mapping):
        mapping = _mapping_from_label2id(label2id)
        if mapping:
            candidates.append(("label2id", mapping))
    return candidates


def _mapping_from_id2label(raw_mapping: Mapping[Any, Any]) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for raw_index, raw_label in raw_mapping.items():
        index = _coerce_int(raw_index)
        if index is None or not isinstance(raw_label, str):
            continue
        mapping[index] = raw_label
    return mapping


def _mapping_from_label2id(raw_mapping: Mapping[Any, Any]) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for raw_label, raw_index in raw_mapping.items():
        index = _coerce_int(raw_index)
        if index is None or not isinstance(raw_label, str):
            continue
        mapping[index] = raw_label
    return mapping


def _coerce_int(value: Any) -> int | None:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value)
    return None


def _normalize_label(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(label).strip().lower())


def _load_tokenizer(tokenizer_dir: Path, *, tokenizer_kind: str, model_kind: str) -> Any:
    if tokenizer_kind == "bert":
        return _load_bert_tokenizer(tokenizer_dir, model_kind=model_kind)
    try:
        from transformers import AutoTokenizer
    except ImportError as exc:
        raise ValueError("transformers harus terpasang untuk tokenizer comment enrichment.") from exc
    return AutoTokenizer.from_pretrained(
        str(tokenizer_dir),
        local_files_only=True,
    )


def _load_bert_tokenizer(tokenizer_dir: Path, *, model_kind: str) -> Any:
    vocab_path = tokenizer_dir / "vocab.txt"
    if not vocab_path.exists() or not vocab_path.is_file():
        raise ValueError(f"{model_kind} tokenizer BERT membutuhkan vocab.txt: {vocab_path}")
    try:
        from transformers import BertTokenizer, BertTokenizerFast
    except ImportError as exc:
        raise ValueError("transformers harus terpasang untuk tokenizer BERT comment enrichment.") from exc

    try:
        return BertTokenizerFast.from_pretrained(
            str(tokenizer_dir),
            local_files_only=True,
        )
    except Exception:
        return BertTokenizer.from_pretrained(
            str(tokenizer_dir),
            local_files_only=True,
        )
