"""Turn parsed JSON into read-only data."""
from types import MappingProxyType
from typing import Any


def freeze(obj: Any) -> Any:
    """Dicts become MappingProxyType, lists and tuples become tuples, recursively; other values pass through."""
    if isinstance(obj, dict):
        return MappingProxyType({key: freeze(value) for key, value in obj.items()})
    if isinstance(obj, (list, tuple)):
        return tuple(freeze(item) for item in obj)
    return obj
