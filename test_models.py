import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()
KEY = os.getenv("GEMINI_API_KEY", "").strip()

MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
]

if not KEY:
    raise SystemExit("GEMINI_API_KEY not found. Check your .env file.")

print("Testing each model with a tiny request...\n")

for model in MODELS:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    start = time.time()
    try:
        r = requests.post(
            url,
            headers={"x-goog-api-key": KEY, "content-type": "application/json"},
            json={"contents": [{"role": "user", "parts": [{"text": "Say hello in five words."}]}]},
            timeout=30,
        )
        secs = time.time() - start
        if r.status_code == 200:
            print(f"{model}: OK in {secs:.1f}s")
        else:
            detail = ""
            try:
                detail = r.json().get("error", {}).get("message", "")[:90]
            except ValueError:
                pass
            print(f"{model}: error {r.status_code} {detail}")
    except requests.RequestException as exc:
        print(f"{model}: failed ({type(exc).__name__})")