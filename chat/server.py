import argparse
import logging
import socket
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

from .linesocket import LineSocket
from .protocol import normalize_nickname, normalize_recipient, normalize_text
from .storage import ChatStorage


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Client:
    nick: str
    conn: LineSocket
    addr: Tuple[str, int]


class ChatServer:
    def __init__(self, host: str, port: int, db_path: str, log_path: str):
        self._host = host
        self._port = port
        self._storage = ChatStorage(db_path)
        self._clients: Dict[str, Client] = {}
        self._clients_lock = threading.Lock()

        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s | %(message)s",
            handlers=[logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler()],
        )
        self._log = logging.getLogger("chat")

    @staticmethod
    def from_args() -> "ChatServer":
        p = argparse.ArgumentParser()
        p.add_argument("--host", default="127.0.0.1")
        p.add_argument("--port", type=int, default=5000)
        p.add_argument("--db", default="chat.db")
        p.add_argument("--log", default="chat.log")
        args = p.parse_args()
        return ChatServer(args.host, args.port, args.db, args.log)

    def run(self) -> None:
        self._log.info(f"SERVER | listening on {self._host}:{self._port}")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((self._host, self._port))
            s.listen()

            while True:
                sock, addr = s.accept()
                threading.Thread(target=self._handle_connection, args=(sock, addr), daemon=True).start()

    def _handle_connection(self, sock: socket.socket, addr: Tuple[str, int]) -> None:
        conn = LineSocket(sock)
        nick: Optional[str] = None
        addr_str = f"{addr[0]}:{addr[1]}"

        try:
            hello = conn.recv_obj()
            if not hello or hello.get("type") != "hello":
                conn.send_obj({"type": "error", "error": "Expected hello"})
                return

            nick = normalize_nickname(hello.get("nickname"))
            if not nick:
                conn.send_obj({"type": "error", "error": "Invalid nickname"})
                return

            with self._clients_lock:
                if nick in self._clients:
                    conn.send_obj({"type": "error", "error": "Nickname already in use"})
                    return
                self._clients[nick] = Client(nick=nick, conn=conn, addr=addr)

            self._log.info(f"CONNECT | nick={nick} | addr={addr_str}")
            conn.send_obj({"type": "hello_ok", "nickname": nick, "ts": utc_iso()})
            self._broadcast_users()

            while True:
                msg = conn.recv_obj()
                if msg is None:
                    break

                mtype = msg.get("type")
                if mtype == "msg":
                    text = normalize_text(msg.get("text"))
                    to = normalize_recipient(msg.get("to"))
                    if not text:
                        self._send_system(conn, "Empty message")
                        continue
                    self._route_message(sender=nick, recipient=to, text=text)
                elif mtype == "history":
                    limit = msg.get("limit", 20)
                    other = msg.get("with")
                    if not isinstance(limit, int):
                        limit = 20
                    if other is not None and not isinstance(other, str):
                        other = None
                    items = self._storage.history(me=nick, other=other, limit=limit)
                    conn.send_obj({"type": "history", "ts": utc_iso(), "with": other or "*", "items": items})
                else:
                    self._send_system(conn, f"Unknown type: {mtype}")

        except Exception as e:
            self._log.info(f"ERROR | addr={addr_str} | {e}")
        finally:
            if nick:
                with self._clients_lock:
                    existing = self._clients.get(nick)
                    if existing and existing.conn is conn:
                        del self._clients[nick]
                self._log.info(f"DISCONNECT | nick={nick} | addr={addr_str}")
                self._broadcast_users()
            conn.close()

    def _send_system(self, conn: LineSocket, text: str) -> None:
        conn.send_obj({"type": "system", "ts": utc_iso(), "text": text})

    def _broadcast_users(self) -> None:
        with self._clients_lock:
            users = sorted(self._clients.keys())
            targets = list(self._clients.values())
        payload = {"type": "users", "users": users}
        for c in targets:
            try:
                c.conn.send_obj(payload)
            except Exception:
                pass

    def _route_message(self, sender: str, recipient: str, text: str) -> None:
        ts = utc_iso()
        self._storage.save_message(ts=ts, sender=sender, recipient=recipient, message=text)
        self._log.info(f"MSG | ts={ts} | sender={sender} | to={recipient} | message={text}")

        payload = {"type": "msg", "ts": ts, "from": sender, "to": recipient, "text": text}

        if recipient == "*" or recipient == "":
            with self._clients_lock:
                targets = [c for n, c in self._clients.items() if n != sender]
            for c in targets:
                try:
                    c.conn.send_obj(payload)
                except Exception:
                    pass
            return

        with self._clients_lock:
            target = self._clients.get(recipient)

        if not target:
            with self._clients_lock:
                sender_client = self._clients.get(sender)
            if sender_client:
                self._send_system(sender_client.conn, f"User '{recipient}' is offline")
            return

        try:
            target.conn.send_obj(payload)
        except Exception:
            pass
