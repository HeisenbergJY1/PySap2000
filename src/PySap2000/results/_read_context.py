"""Context-scoped state with a shared lifetime, keyed by model identity."""
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING, Union, Optional

if TYPE_CHECKING:
    from .metadata import ResultMetadata


@dataclass
class _UnitContext:
    metadata: "Optional[ResultMetadata]" = None


@dataclass
class _ReadContext:
    model: Any
    selection: Union[dict, None]
    units: Union[_UnitContext, None] = None  # Populated only by an explicit read scope.
    managed_write: bool = False


_contexts: ContextVar[tuple[_ReadContext, ...]] = ContextVar("result_read_contexts", default=())


def current_context(model):
    return next((context for context in reversed(_contexts.get()) if context.model is model), None)


def invalidate_selection(model, *, all_contexts=False):
    """Public setup writes or failed restores make the cached state uncertain."""
    contexts = _contexts.get() if all_contexts else (current_context(model),)
    for context in contexts:
        if context is not None and context.model is model and not context.managed_write:
            context.selection = None
