"""Polite HTTP for the collectors (docs/ideas-spec.md §2): a descriptive User-Agent, 20 s timeouts, at most 2 requests
a second per host (or a longer gap where a host asks for one), and retries only where the spec allows them.
Standard library only. Nothing about who fetched is stored; only the responses' titles and short texts are kept."""
import json
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from ...config import get_settings

TIMEOUT = 20
MAX_BYTES = 8 * 1024 * 1024


class FetchError(Exception):
    pass


def user_agent() -> str:
    contact = get_settings().research_contact.strip()
    return f"AdForge-research/1.0 (+{contact})" if contact else "AdForge-research/1.0"


class Fetcher:
    """One per collection. min_gap: seconds between requests to one host (default 0.5 = 2 a second)."""

    def __init__(self, min_gap: float = 0.5, gaps: dict[str, float] | None = None, sleep=time.sleep, opener=None):
        self.min_gap, self.gaps, self.sleep = min_gap, gaps or {}, sleep
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self._open = opener or urllib.request.urlopen

    def _wait(self, host: str) -> None:
        gap = self.gaps.get(host, self.min_gap)
        with self._lock:  # reserve this host's next slot, then wait outside the lock (other hosts keep going)
            now = time.monotonic()
            last = self._last.get(host)
            at = now if last is None else max(now, last + gap)
            self._last[host] = at
        if at > now:
            self.sleep(at - now)

    def get(self, url: str, *, retries: int = 0, retry_on: tuple[int, ...] = (429, 500, 502, 503, 504), backoff: float = 2.0) -> bytes:
        host = urlsplit(url).hostname or ""
        last_err, wait = None, 0.0
        for attempt in range(retries + 1):
            self._wait(host)
            req = urllib.request.Request(url, headers={"User-Agent": user_agent(), "Accept": "*/*"})
            try:
                with self._open(req, timeout=TIMEOUT) as r:
                    body = r.read(MAX_BYTES + 1)
                    if len(body) > MAX_BYTES:
                        raise FetchError("response too large")
                    return body
            except urllib.error.HTTPError as e:
                last_err = FetchError(f"HTTP {e.code}")
                if e.code not in retry_on:
                    break
                try:  # a host that says how long to wait is waited for (up to a minute)
                    wait = min(60.0, float(e.headers.get("Retry-After") or 0))
                except (TypeError, ValueError):
                    wait = 0.0
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                reason = getattr(e, "reason", e)
                last_err = FetchError(f"network: {str(reason)[:120]}")
            if attempt < retries:
                self.sleep(max(wait, backoff * (attempt + 1)))
                wait = 0.0
        raise last_err or FetchError("failed")

    def json(self, url: str, **kw):
        body = self.get(url, **kw)
        try:
            return json.loads(body.decode("utf-8", errors="replace"))
        except ValueError as e:
            raise FetchError(f"not JSON: {str(e)[:80]}") from None
