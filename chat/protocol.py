import json
from dataclasses import dataclass
from typing import Any, Dict, Optional


def dumps_line(obj: Dict[str, Any]) -> bytes:
    return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")


def loads_line(line: str) -> Optional[Dict[str, Any]]:
    line = line.strip()
    if not line:
        return None
    try:
        value = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(value, dict):
        return None
    return value


def normalize_nickname(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    nick = value.strip()
    if not (1 <= len(nick) <= 24):
        return None
    return nick


def normalize_text(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    return text


def normalize_recipient(value: Any) -> str:
    if not isinstance(value, str):
        return "*"
    to = value.strip()
    return to if to else "*"


@dataclass(frozen=True)
class Msg:
    sender: str
    recipient: str
    text: str
    ts: str
