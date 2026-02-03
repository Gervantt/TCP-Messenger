import argparse
import socket
import threading
from datetime import datetime
from typing import Optional

from .linesocket import LineSocket


def now_time() -> str:
    return datetime.now().strftime("%H:%M:%S")


class ChatClient:
    def __init__(self, host: str, port: int, nick: str):
        self._host = host
        self._port = port
        self._nick = nick
        self._conn: Optional[LineSocket] = None

    @staticmethod
    def from_args() -> "ChatClient":
        p = argparse.ArgumentParser()
        p.add_argument("--host", default="127.0.0.1")
        p.add_argument("--port", type=int, default=5000)
        p.add_argument("--nick", required=True)
        args = p.parse_args()
        return ChatClient(args.host, args.port, args.nick)

    def run(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((self._host, self._port))
        self._conn = LineSocket(sock)

        self._conn.send_obj({"type": "hello", "nickname": self._nick})

        receiver = threading.Thread(target=self._receive_loop, daemon=True)
        receiver.start()

        self._print_help()
        try:
            while True:
                line = input("> ").strip()
                if not line:
                    continue
                if line == "/quit":
                    break
                if line.startswith("/all "):
                    self._send_msg("*", line[5:].strip())
                    continue
                if line.startswith("/w "):
                    parts = line.split(" ", 2)
                    if len(parts) < 3:
                        print("Usage: /w <nickname> <message>")
                        continue
                    self._send_msg(parts[1].strip(), parts[2].strip())
                    continue
                if line.startswith("/historywith"):
                    parts = line.split()
                    if len(parts) < 2:
                        print("Usage: /historywith <nick> [N]")
                        continue
                    limit = 20
                    if len(parts) >= 3 and parts[2].isdigit():
                        limit = int(parts[2])
                    self._conn.send_obj({"type": "history", "with": parts[1], "limit": limit})
                    continue
                if line.startswith("/history"):
                    parts = line.split()
                    limit = 20
                    if len(parts) >= 2 and parts[1].isdigit():
                        limit = int(parts[1])
                    self._conn.send_obj({"type": "history", "limit": limit})
                    continue

                self._send_msg("*", line)

        finally:
            try:
                self._conn.close()
            except Exception:
                pass

    def _send_msg(self, to: str, text: str) -> None:
        if not self._conn:
            return
        if not text:
            return
        self._conn.send_obj({"type": "msg", "to": to, "text": text})

    def _receive_loop(self) -> None:
        if not self._conn:
            return
        try:
            while True:
                msg = self._conn.recv_obj()
                if msg is None:
                    print(f"\n[{now_time()}] disconnected")
                    break
                self._handle_server_msg(msg)
        except Exception as e:
            print(f"\n[{now_time()}] disconnected ({e})")

    def _handle_server_msg(self, msg: dict) -> None:
        t = msg.get("type")

        if t == "hello_ok":
            print(f"[{now_time()}] connected as {msg.get('nickname')}")
            return

        if t == "users":
            users = msg.get("users", [])
            if isinstance(users, list):
                print(f"\n[{now_time()}] online: {', '.join(str(u) for u in users)}")
                print("> ", end="", flush=True)
            return

        if t == "system":
            print(f"\n[{msg.get('ts', '')}] (system) {msg.get('text', '')}")
            print("> ", end="", flush=True)
            return

        if t == "msg":
            ts = msg.get("ts", "")
            frm = msg.get("from", "?")
            to = msg.get("to", "*")
            text = msg.get("text", "")
            arrow = "→ all" if to == "*" else f"→ {to}"
            print(f"\n[{ts}] {frm} {arrow}: {text}")
            print("> ", end="", flush=True)
            return

        if t == "history":
            with_user = msg.get("with", "*")
            items = msg.get("items", [])
            print(f"\n--- history (with={with_user}) ---")
            if isinstance(items, list):
                for it in items:
                    ts = it.get("ts", "")
                    sender = it.get("sender", "?")
                    recipient = it.get("recipient", "*")
                    text = it.get("message", "")
                    arrow = "→ all" if recipient == "*" else f"→ {recipient}"
                    print(f"[{ts}] {sender} {arrow}: {text}")
            print("--- end ---")
            print("> ", end="", flush=True)
            return

        if t == "error":
            print(f"\n[{now_time()}] ERROR: {msg.get('error')}")
            print("> ", end="", flush=True)
            return

        print(f"\n[{now_time()}] server: {msg}")
        print("> ", end="", flush=True)

    def _print_help(self) -> None:
        print("Commands:")
        print("  /all <message>               broadcast")
        print("  /w <nickname> <message>      direct message")
        print("  /history [N]                 last N messages (global)")
        print("  /historywith <nick> [N]      history between you and nick")
        print("  /quit                        exit")
        print()
