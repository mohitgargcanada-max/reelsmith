from __future__ import annotations

import inspect
from collections.abc import Callable


def supported_kwargs(fn: Callable, options: dict) -> dict:
    signature = inspect.signature(fn)
    if any(param.kind == inspect.Parameter.VAR_KEYWORD for param in signature.parameters.values()):
        return dict(options)
    return {name: value for name, value in options.items() if name in signature.parameters}
