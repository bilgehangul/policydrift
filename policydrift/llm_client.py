"""LLM access through the APIM gateway: key pool, per-key token buckets, disk cache, retries.

Gateway shape (confirmed by scripts/probe_apim.py on 2026-12-12): Anthropic Messages API at
`<APIM_BASE_URL>/anthropic/v1/messages`, subscription key in `x-api-key`.

Model notes (claude-sonnet-5-5): sampling parameters (temperature) are rejected, and thinking cannot be
"disabled"; we send `thinking: between_tools` (no reasoning before the answer) and constrain output with a
JSON schema (`output_config.format`) for determinism instead of temperature 0.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import anthropic

from .config import settings

log = logging.getLogger(__name__)

HEADROOM = 0.9  # use 90% of the per-key budget (spec: ~45k of 50k TPM)


def _keys() -> list[str]:
    return [k.strip() for k in os.getenv("APIM_API_KEYS", "").split(",") if k.strip()]


def estimate_tokens(*texts: str) -> int:
    return sum(len(t) for t in texts) // 4 + 1


@dataclass
class KeyBucket:
    """Token bucket for one key. Capacity = one minute of budget."""
    idx: int
    key: str = field(repr=False)
    rate_per_min: float
    tokens: float = 0.0
    updated: float = field(default_factory=time.monotonic)
    cooldown_until: float = 0.0
    used_total: int = 0
    calls: int = 0
    n_429: int = 0
    n_5xx: int = 0

    def __post_init__(self):
        self.tokens = self.rate_per_min

    def refill(self) -> None:
        now = time.monotonic()
        self.tokens = min(self.rate_per_min, self.tokens + (now - self.updated) * self.rate_per_min / 60)
        self.updated = now

    def available(self) -> float:
        self.refill()
        return -1e9 if time.monotonic() < self.cooldown_until else self.tokens


class KeyPool:
    def __init__(self, keys: list[str], tpm_per_key: float, max_keys: int | None = None):
        if not keys:
            raise RuntimeError("APIM_API_KEYS is empty; add keys to .env")
        keys = keys[:max_keys] if max_keys else keys
        self.buckets = [KeyBucket(i, k, tpm_per_key * HEADROOM) for i, k in enumerate(keys)]
        self.lock = threading.Lock()

    def acquire(self, est: int) -> KeyBucket:
        """Block until some key has `est` tokens; dispatch to the key with the most budget."""
        while True:
            with self.lock:
                b = max(self.buckets, key=lambda x: x.available())
                if b.available() >= min(est, b.rate_per_min):
                    b.tokens -= est
                    return b
                wait = max(0.2, (min(est, b.rate_per_min) - b.tokens) * 60 / b.rate_per_min) \
                    if time.monotonic() >= b.cooldown_until else b.cooldown_until - time.monotonic()
            time.sleep(min(wait, 5))

    def settle(self, b: KeyBucket, est: int, actual: int) -> None:
        with self.lock:
            b.tokens -= actual - est  # correct the estimate with real usage
            b.used_total += actual
            b.calls += 1

    def cool(self, b: KeyBucket, seconds: float, kind: str = "429") -> None:
        with self.lock:
            b.cooldown_until = max(b.cooldown_until, time.monotonic() + seconds)
            if kind == "429":
                b.n_429 += 1
            else:
                b.n_5xx += 1

    def cool_all(self, seconds: float) -> None:
        with self.lock:
            until = time.monotonic() + seconds
            for b in self.buckets:
                b.cooldown_until = max(b.cooldown_until, until)

    def report(self) -> list[dict]:
        return [{"key": f"#{b.idx}", "calls": b.calls, "tokens": b.used_total, "429s": b.n_429, "5xx": b.n_5xx} for b in self.buckets]


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, model: str | None = None, max_keys: int | None = None, cache_dir: Path | None = None):
        self.model = model or os.getenv("LLM_MODEL", "claude-sonnet-5-5")
        self.base_url = os.getenv("APIM_BASE_URL", "").rstrip("/") + "/anthropic"
        tpm = float(os.getenv("LLM_TOKENS_PER_MIN_PER_KEY", 50000))
        self.pool = KeyPool(_keys(), tpm, max_keys)
        self.cache_dir = cache_dir or settings.data_dir / "llm_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._clients: dict[int, anthropic.Anthropic] = {}
        self.stats = {"cache_hits": 0, "calls": 0, "input_tokens": 0, "output_tokens": 0}
        self._stats_lock = threading.Lock()
        # Spending cap for unattended runs: after this many paid calls, further misses fail fast (0 = no cap).
        self.max_calls = int(os.getenv("LLM_MAX_CALLS", "0") or 0)
        self._started = 0

    def _client(self, b: KeyBucket) -> anthropic.Anthropic:
        if b.idx not in self._clients:
            # The gateway reads the subscription key from x-api-key; set it explicitly.
            self._clients[b.idx] = anthropic.Anthropic(
                base_url=self.base_url, api_key=b.key, default_headers={"x-api-key": b.key},
                max_retries=0, timeout=300)
        return self._clients[b.idx]

    def cache_key(self, system: str, user: str, schema: dict | None, tag: str) -> str:
        # Never includes the API key, so results are shared across keys.
        h = hashlib.sha256(json.dumps([self.model, system, user, schema], sort_keys=True).encode()).hexdigest()[:24]
        return f"{tag}__{h}" if tag else h

    def complete(self, system: str, user: str, schema: dict | None = None, *, tag: str = "",
                 max_tokens: int = 8000, attempts: int = 8) -> dict:
        """One analysis call. Returns parsed JSON (if schema) or {"text": ...}, plus "_usage"."""
        ck = self.cache_key(system, user, schema, tag)
        path = self.cache_dir / f"{ck}.json"
        if path.exists():
            with self._stats_lock:
                self.stats["cache_hits"] += 1
            return json.loads(path.read_text(encoding="utf-8"))

        with self._stats_lock:
            if self.max_calls and self._started >= self.max_calls:
                raise LLMError(f"LLM_MAX_CALLS={self.max_calls} reached; skipping {tag}")
            self._started += 1
        est = estimate_tokens(system, user) + max_tokens // 4
        kwargs = dict(model=self.model, max_tokens=max_tokens, system=system,
                      thinking={"type": "between_tools"},
                      messages=[{"role": "user", "content": user}])
        oc: dict = {"effort": "medium"}
        if schema:
            oc["format"] = {"type": "json_schema", "schema": schema}
        kwargs["output_config"] = oc

        last_err: Exception | None = None
        for attempt in range(attempts):
            b = self.pool.acquire(est)
            try:
                msg = self._client(b).messages.create(**kwargs)
            except anthropic.RateLimitError as e:
                ra = _retry_after(e) or min(60, 5 * 2 ** attempt)
                log.warning("429 on key #%d; cooling %.0fs", b.idx, ra)
                self.pool.cool(b, ra)
                self.pool.settle(b, est, 0)
                last_err = e
                continue
            except anthropic.APIStatusError as e:
                if e.status_code >= 500:
                    # Overload / circuit breaker on this key's backend: bench only this key,
                    # the other keys have their own limits and keep working.
                    wait = min(120, max(_retry_after(e) or 0, 10 * 2 ** min(attempt, 3))) + random.random() * 5
                    log.warning("%s on key #%d; benching it %.0fs", e.status_code, b.idx, wait)
                    self.pool.settle(b, est, 0)
                    self.pool.cool(b, wait, kind="5xx")
                    last_err = e
                    continue
                raise LLMError(f"{e.status_code}: {str(e)[:300]}") from e
            except (anthropic.APIConnectionError, anthropic.APITimeoutError) as e:
                self.pool.settle(b, est, 0)
                self.pool.cool(b, min(60, 2 ** attempt + random.random()), kind="conn")
                last_err = e
                continue

            used = msg.usage.input_tokens + msg.usage.output_tokens
            self.pool.settle(b, est, used)
            with self._stats_lock:
                self.stats["calls"] += 1
                self.stats["input_tokens"] += msg.usage.input_tokens
                self.stats["output_tokens"] += msg.usage.output_tokens
            if msg.stop_reason == "refusal":
                raise LLMError(f"refusal: {getattr(msg, 'stop_details', None)}")
            if msg.stop_reason == "max_tokens":
                raise LLMError("hit max_tokens; raise the limit or shrink the batch")
            text = "".join(bl.text for bl in msg.content if bl.type == "text")
            out = json.loads(text) if schema else {"text": text}
            out["_usage"] = {"input": msg.usage.input_tokens, "output": msg.usage.output_tokens,
                             "model": msg.model, "key": f"#{b.idx}"}
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
            return out
        raise LLMError(f"gave up after {attempts} attempts: {last_err}")


def _retry_after(e: anthropic.APIStatusError) -> float | None:
    """Retry-After as seconds or HTTP date (header or, for APIM circuit breakers, the message text)."""
    import re
    from email.utils import parsedate_to_datetime
    from datetime import datetime, timezone
    v = None
    try:
        v = e.response.headers.get("retry-after")
    except Exception:
        pass
    if not v:
        m = re.search(r"Retry-After:\s*([^.)\n]+GMT)", str(e))
        v = m.group(1) if m else None
    if not v:
        return None
    try:
        return max(0.0, float(v))
    except ValueError:
        try:
            return max(0.0, (parsedate_to_datetime(v) - datetime.now(timezone.utc)).total_seconds())
        except Exception:
            return None
