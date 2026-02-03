import socket
import threading
from typing import Any, Dict, Optional

from .protocol import dumps_line, loads_line


class LineSocket:
    def __init__(self, sock: socket.socket):
        self._sock = sock
        self._send_lock = threading.Lock()
        self._reader = sock.makefile("r", encoding="utf-8", newline="\n")

    def recv_obj(self) -> Optional[Dict[str, Any]]:
        line = self._reader.readline()
        if not line:
            return None
        return loads_line(line)

    def send_obj(self, obj: Dict[str, Any]) -> None:
        data = dumps_line(obj)
        with self._send_lock:
            self._sock.sendall(data)

    def close(self) -> None:
        try:
            self._reader.close()
        except Exception:
            pass
        try:
            self._sock.close()
        except Exception:
            pass
