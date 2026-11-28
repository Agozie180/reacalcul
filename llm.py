"""Plain-language explanations for recall decisions.

The deterministic matcher in app.py decides whether a serial is covered. The model
here only explains that decision. Its answer is shown only if every model or code it
mentions appears in the official notice or the saved label, and it never contradicts
the verdict. Otherwise callers fall back to the matcher's own wording.

Any OpenAI-compatible chat endpoint works:
  REACALCUL_LLM_URL    default https://text.pollinations.ai/openai (keyless, public)
                       local Ollama: http://localhost:11434/v1
                       Ollama cloud: https://ollama.com/v1 (needs REACALCUL_LLM_KEY)
  REACALCUL_LLM_MODEL  default "openai"; for Ollama use a pulled model, e.g. "gpt-oss:20b"
  REACALCUL_LLM_KEY    optional bearer token
  REACALCUL_LLM=off    disable the feature
"""
import json
import os
import re
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

URL = os.environ.get("REACALCUL_LLM_URL", "https://text.pollinations.ai/openai").rstrip("/")
MODEL = os.environ.get("REACALCUL_LLM_MODEL", "openai")
KEY = os.environ.get("REACALCUL_LLM_KEY", "")
ENABLED = os.environ.get("REACALCUL_LLM", "on").lower() != "off"
TIMEOUT = 25
MAX_WAIT = 50
MAX_REPLY = 700
RATE_LIMIT = 20
RATE_WINDOW = 60
CACHE_LIMIT = 256

TOKENS = re.compile(r"\b(?:EFMIS[0-9]+(?:-[A-Z0-9]+)?|A[0-9]{4})\b", re.I)
CLAIMS_COVERED = re.compile(r"\b(?:is|are|now) (?:now )?(?:covered|included|affected)\b", re.I)
OPPOSITES = {
    "covered": re.compile(r"\b(?:is|remains|are) (?:not covered|outside|not included|not affected)\b", re.I),
    "outside_serial": CLAIMS_COVERED,
    "outside_model": CLAIMS_COVERED,
}

_lock = threading.Lock()
_cache = {}
_calls = []


class Unavailable(Exception):
    pass


def endpoint():
    return URL if URL.endswith("/chat/completions") or URL.endswith("/openai") else URL + "/chat/completions"


def _allow():
    now = time.monotonic()
    with _lock:
        _calls[:] = [stamp for stamp in _calls if now - stamp < RATE_WINDOW]
        if len(_calls) >= RATE_LIMIT:
            return False
        _calls.append(now)
        return True


def retry_after(error):
    """Seconds a rate-limited provider asks us to wait, or None."""
    header = error.headers.get("Retry-After") if error.headers else None
    if header and header.isdigit():
        return int(header)
    try:
        match = re.search(r"[Rr]etry after (\d+)s", error.read(4000).decode("utf-8", "replace"))
    except OSError:
        return None
    return int(match.group(1)) if match else None


def chat(messages, max_tokens=900):
    headers = {"Content-Type": "application/json", "User-Agent": "reacalcul/1.0"}
    if KEY:
        headers["Authorization"] = "Bearer " + KEY
    body = json.dumps({"model": MODEL, "messages": messages, "max_tokens": max_tokens, "temperature": 0.2}).encode()
    for attempt in (1, 2):
        try:
            with urlopen(Request(endpoint(), body, headers), timeout=TIMEOUT) as response:
                data = json.loads(response.read(200_000))
            text = data["choices"][0]["message"]["content"]
            break
        except HTTPError as error:
            wait = retry_after(error)
            if attempt == 1 and error.code in (402, 429) and wait is not None and wait <= MAX_WAIT:
                time.sleep(wait + 1)
                continue
            raise Unavailable(f"HTTP {error.code}") from None
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            raise Unavailable(type(error).__name__) from None
    if not isinstance(text, str) or not text.strip():
        raise Unavailable("empty reply")
    return text.strip()


def grounded(text, notice_text, model, serial, status):
    """True when the reply cites only known codes and does not contradict the verdict."""
    if len(text) > MAX_REPLY or re.search(r"https?://|<[a-z/]", text, re.I):
        return False
    allowed = {token.upper() for token in TOKENS.findall(notice_text)} | {model.upper(), serial.upper()}
    if any(token.upper() not in allowed for token in TOKENS.findall(text)):
        return False
    opposite = OPPOSITES.get(status)
    return not (opposite and opposite.search(text))


def explain(notice, notice_text, model, serial, verdict):
    """Return {"text", "model"} or raise Unavailable."""
    if not ENABLED:
        raise Unavailable("disabled")
    key = (notice["id"], model, serial, verdict["status"], MODEL)
    with _lock:
        if key in _cache:
            return _cache[key]
    if not _allow():
        raise Unavailable("rate limited")
    system = (
        "You explain U.S. CPSC recall notices to a consumer in plain English. "
        "A separate rule engine has already decided the verdict. Do not change or second-guess it. "
        "Use only facts from the notice text provided. Do not invent model numbers, serial codes, dates, "
        "links or remedies. Write 2 to 3 short sentences, no markdown, no headings."
    )
    user = (
        f"Notice title: {notice['title']}\nNotice date: {notice['date']}\n"
        f"Notice text: {notice_text}\n\n"
        f"Consumer's fridge: model {model}, serial {serial or 'not given'}\n"
        f"Verdict from the rule engine: {verdict['status']} ({verdict['reason']})\n"
        f"Rule that decided it: {verdict.get('evidence', 'none')}\n\n"
        "Explain what this means for this consumer and why."
    )
    text = chat([{"role": "system", "content": system}, {"role": "user", "content": user}])
    if not grounded(text, notice_text, model, serial, verdict["status"]):
        raise Unavailable("ungrounded reply")
    result = {"text": text, "model": MODEL}
    with _lock:
        if len(_cache) >= CACHE_LIMIT:
            _cache.clear()
        _cache[key] = result
    return result
