"""Turn Python arguments into what the API accepts.

Amounts travel as decimal strings. A float is refused everywhere: 0.1 + 0.2
is not 0.3, and the API hashes the amount string for idempotent replays.
"""
from decimal import Decimal
from typing import Any, Dict, Mapping

FLOAT_ERROR = (
    "{name}: floats are not accepted — pass the amount as a string or a "
    'decimal.Decimal, for example "5" or Decimal("0.1")'
)


def _decimal(name: str, value: Decimal) -> str:
    if not value.is_finite():
        raise ValueError(f"{name}: {value} is not a finite amount")
    return format(value, "f")


def _json(name: str, value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, float):
        raise TypeError(FLOAT_ERROR.format(name=name))
    if isinstance(value, Decimal):
        return _decimal(name, value)
    if isinstance(value, Mapping):
        return {str(k): _json(f"{name}.{k}", v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(f"{name}[{i}]", v) for i, v in enumerate(value)]
    return value


def _text(name: str, value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        raise TypeError(FLOAT_ERROR.format(name=name))
    if isinstance(value, Decimal):
        return _decimal(name, value)
    if isinstance(value, (Mapping, list, tuple)):
        raise TypeError(f"{name}: a nested value cannot go into a query string")
    return str(value)


def json_body(params: Mapping[str, Any]) -> Dict[str, Any]:
    """A POST body: arguments left at None are omitted."""
    return {k: _json(k, v) for k, v in params.items() if v is not None}


def query(params: Mapping[str, Any]) -> Dict[str, str]:
    """A GET query: None omitted, a list becomes comma-separated values."""
    out: Dict[str, str] = {}
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, (list, tuple)):
            out[key] = ",".join(_text(key, item) for item in value)
        else:
            out[key] = _text(key, value)
    return out
