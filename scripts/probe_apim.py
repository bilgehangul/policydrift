"""One-off: discover the APIM request shape (paths x auth headers). Prints status only, never keys."""
import os, httpx
from dotenv import load_dotenv
load_dotenv(".env")
base = os.environ["APIM_BASE_URL"].rstrip("/")
key = os.environ["APIM_API_KEYS"].split(",")[0].strip()
model = os.environ.get("LLM_MODEL", "claude-sonnet-5-5")
body = {"model": model, "max_tokens": 16, "messages": [{"role": "user", "content": "Reply with: ok"}]}
headers = {"x-api-key": {"x-api-key": key}, "api-key": {"api-key": key},
           "Ocp-Apim-Subscription-Key": {"Ocp-Apim-Subscription-Key": key},
           "bearer": {"Authorization": f"Bearer {key}"}}
paths = ["/v1/messages", "/anthropic/v1/messages", "/claude/v1/messages", "/messages"]
for p in paths:
    for hn, h in headers.items():
        try:
            r = httpx.post(base + p, json=body, headers={**h, "anthropic-version": "2023-06-01",
                           "content-type": "application/json"}, timeout=30)
            txt = r.text.replace(key, "***")[:160].replace("\n", " ")
            print(f"{r.status_code} {p:28s} {hn:26s} {txt}")
            if r.status_code == 200:
                raise SystemExit
        except httpx.HTTPError as e:
            print("ERR", p, hn, type(e).__name__)
