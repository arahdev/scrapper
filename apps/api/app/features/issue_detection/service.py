# ruff: noqa: F401,F403
"""Compatibility facade that re-exports the issue detection domain modules."""

from __future__ import annotations

import sys as _sys
from types import ModuleType as _ModuleType

from . import _runtime as _runtime
from . import assignment as _assignment
from . import cluster_quality as _cluster_quality
from . import cluster_refinement as _cluster_refinement
from . import clustering as _clustering
from . import domain as _domain
from . import embedding as _embedding
from . import event_identity as _event_identity
from . import generation as _generation
from . import lifecycle as _lifecycle
from . import llm as _llm
from . import matching as _matching
from . import merge as _merge
from . import metrics as _metrics
from . import pipeline as _pipeline
from . import preview as _preview
from . import reconciliation as _reconciliation
from . import temporal_identity as _temporal_identity
from . import visualization as _visualization

_ISSUE_DETECTION_MODULES = (
    _runtime,
    _domain,
    _metrics,
    _llm,
    _embedding,
    _assignment,
    _clustering,
    _cluster_refinement,
    _cluster_quality,
    _generation,
    _matching,
    _event_identity,
    _merge,
    _reconciliation,
    _temporal_identity,
    _pipeline,
    _preview,
    _visualization,
    _lifecycle,
)
_SERVICE_INTERNAL_NAMES = {
    "_ModuleType",
    "_SERVICE_INTERNAL_NAMES",
    "_ISSUE_DETECTION_MODULES",
    "_IssueDetectionServiceModule",
    "_collect_exports",
    "_is_exportable",
    "_sys",
    "_wire_module_globals",
}


def _is_exportable(name: str, value: object) -> bool:
    if name.startswith("__"):
        return False
    if name in _SERVICE_INTERNAL_NAMES:
        return False
    return not (
        isinstance(value, _ModuleType)
        and value.__name__.startswith("app.features.issue_detection")
    )


def _collect_exports() -> dict[str, object]:
    exports: dict[str, object] = {}
    for module in _ISSUE_DETECTION_MODULES:
        for name, value in vars(module).items():
            if _is_exportable(name, value):
                exports[name] = value
    return exports


def _wire_module_globals() -> None:
    exports = _collect_exports()
    for module in _ISSUE_DETECTION_MODULES[1:]:
        module.__dict__.update(exports)
    globals().update(exports)


_wire_module_globals()


class _IssueDetectionServiceModule(_ModuleType):
    def __setattr__(self, name: str, value: object) -> None:
        _ModuleType.__setattr__(self, name, value)
        if name.startswith("__"):
            return
        for module in _ISSUE_DETECTION_MODULES:
            if hasattr(module, name):
                setattr(module, name, value)


_sys.modules[__name__].__class__ = _IssueDetectionServiceModule

__all__ = [name for name, value in globals().items() if _is_exportable(name, value)]
