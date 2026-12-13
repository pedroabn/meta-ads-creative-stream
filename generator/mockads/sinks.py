import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

from . import config as C

DEBUG_SINKS = os.getenv("DEBUG_SINKS", "0") == "1"
RETRY_STATUS = {429, 500, 502, 503, 504}


class FileSink:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = self.path.open("w", encoding="utf-8")
        self.sent = 0

    def send(self, events: list[dict]) -> None:
        for e in events:
            self.fh.write(json.dumps(e, separators=(",", ":")) + "\n")
        self.sent += len(events)

    def close(self) -> dict:
        self.fh.close()
        return {"sent": self.sent, "path": str(self.path)}


class StdoutSink:
    def __init__(self):
        self.sent = 0

    def send(self, events: list[dict]) -> None:
        for e in events:
            sys.stdout.write(json.dumps(e, separators=(",", ":")) + "\n")
        self.sent += len(events)

    def close(self) -> dict:
        return {"sent": self.sent}


class HttpSink:
    def __init__(self, base_url: str):
        self.url = base_url.rstrip("/") + C.INGEST_PATH
        self.audience = base_url.rstrip("/")
        self.session = requests.Session()
        self.token = None
        self.token_at = 0.0
        self.sent = 0
        self.accepted = 0
        self.rejected = 0

    def auth_header(self) -> dict:
        if self.token is None or time.time() - self.token_at > 1800:
            self.token = fetch_identity_token(self.audience)
            self.token_at = time.time()
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def send(self, events: list[dict]) -> None:
        body = {"events": events}
        for attempt in range(C.HTTP_RETRIES + 1):
            try:
                r = self.session.post(self.url, json=body, headers=self.auth_header(), timeout=C.HTTP_TIMEOUT_S)
            except requests.RequestException as exc:
                if attempt == C.HTTP_RETRIES:
                    raise
                if DEBUG_SINKS:
                    print(f"[sink] erro de rede {exc!r}, tentativa {attempt + 1}", file=sys.stderr)
                time.sleep(2**attempt)
                continue
            if r.status_code in RETRY_STATUS and attempt < C.HTTP_RETRIES:
                time.sleep(2**attempt)
                continue
            if r.status_code == 401 and attempt < C.HTTP_RETRIES:
                self.token = None
                continue
            r.raise_for_status()
            data = r.json()
            self.sent += len(events)
            self.accepted += data.get("accepted", 0)
            self.rejected += len(data.get("rejected", []))
            if DEBUG_SINKS:
                print(f"[sink] lote {len(events)} -> {data.get('accepted')} aceitos", file=sys.stderr)
            return

    def close(self) -> dict:
        return {"sent": self.sent, "accepted": self.accepted, "rejected": self.rejected}


def fetch_identity_token(audience: str) -> str | None:
    try:
        import google.auth.transport.requests
        import google.oauth2.id_token

        return google.oauth2.id_token.fetch_id_token(google.auth.transport.requests.Request(), audience)
    except Exception as exc:
        if DEBUG_SINKS:
            print(f"[sink] fetch_id_token falhou ({exc!r}), tentando gcloud", file=sys.stderr)
    gcloud = shutil.which("gcloud") or shutil.which("gcloud.cmd")
    if not gcloud:
        return None
    out = subprocess.run([gcloud, "auth", "print-identity-token"], capture_output=True, text=True, check=True)
    return out.stdout.strip() or None


def build_sink(kind: str, url: str | None, out: str | None):
    if kind == "http":
        if not url:
            raise SystemExit("defina --url ou a variável INGEST_URL")
        return HttpSink(url)
    if kind == "file":
        return FileSink(out or "data/events.ndjson")
    return StdoutSink()
