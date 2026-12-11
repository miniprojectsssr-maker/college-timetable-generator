"""Vercel Serverless Python entrypoint delegating to backend.main.RequestHandler."""

import os
import sys
from urllib.parse import parse_qs, urlencode, urlparse

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend.main import RequestHandler


class handler(RequestHandler):
    def _normalize_vercel_path(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        raw_override = qs.get("__path")
        if raw_override and raw_override[0]:
            target_path = raw_override[0]
            if not target_path.startswith("/"):
                target_path = "/" + target_path
            remaining = {k: v for k, v in qs.items() if k != "__path"}
            encoded = urlencode(remaining, doseq=True)
            self.path = f"{target_path}?{encoded}" if encoded else target_path

    def _dispatch(self, method: str) -> None:
        self._normalize_vercel_path()
        super()._dispatch(method)
