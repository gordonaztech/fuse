"""Where the two feeds are read from: the Fuse site over HTTPS, or a folder of JSON files (tests, dry runs)."""
from __future__ import annotations

import os
import urllib.parse
import urllib.request

USER_AGENT = "fuse-sn47-validator"


def http_get(url: str, timeout: float = 20.0, max_bytes: int = 20_000_000) -> str:
    if not url.lower().startswith(("https://", "http://")):
        raise ValueError(f"not an http(s) url: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 (scheme checked above)
        data = r.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"response larger than {max_bytes} bytes: {url}")
    return data.decode("utf-8")


class HttpFeeds:
    def __init__(self, base: str = "https://usefuse.io", timeout: float = 20.0, max_bytes: int = 20_000_000):
        self.base, self.timeout, self.max_bytes = base.rstrip("/"), timeout, max_bytes

    def _get(self, path: str) -> str:
        return http_get(self.base + path, self.timeout, self.max_bytes)

    def partners(self) -> str:
        return self._get("/api/partners")

    def sales_days(self) -> str:
        return self._get("/api/sales")

    def sales_day(self, day: str) -> str:
        return self._get("/api/sales?day=" + urllib.parse.quote(day))


class FileFeeds:
    """<dir>/partners.json, <dir>/sales/index.json, <dir>/sales/<day>.json"""

    def __init__(self, path: str):
        self.path = path

    def _read(self, *parts: str) -> str:
        with open(os.path.join(self.path, *parts), encoding="utf-8") as f:
            return f.read()

    def partners(self) -> str:
        return self._read("partners.json")

    def sales_days(self) -> str:
        return self._read("sales", "index.json")

    def sales_day(self, day: str) -> str:
        return self._read("sales", day + ".json")
