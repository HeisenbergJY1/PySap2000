"""Python 3.9 result records with keyword-only metadata."""

from dataclasses import dataclass
from functools import wraps
from inspect import Parameter, signature


def result_dataclass(cls):
    cls = dataclass(cls)
    original = cls.__init__
    parameters = list(signature(original).parameters.values())
    positional_count = len(parameters) - 2  # self and metadata
    public = [p for p in parameters if p.name != "metadata"]
    public.append(
        Parameter(
            "metadata",
            Parameter.KEYWORD_ONLY,
            default=None,
            annotation=cls.__annotations__["metadata"],
        )
    )

    @wraps(original)
    def initialize(self, *args, metadata=None, **kwargs):
        if len(args) > positional_count:
            raise TypeError("metadata must be passed as a keyword argument")
        original(self, *args, metadata=metadata, **kwargs)

    initialize.__signature__ = signature(original).replace(parameters=public)
    cls.__init__ = initialize
    return cls
