import os
import time

import requests

RETRY_CODES = {429, 500, 502, 503, 504}


def _models():
    primary = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite").strip()
    models = [primary]
    if fallback and fallback != primary:
        models.append(fallback)
    return models


def _error_text(r):
    try:
        return r.json().get("error", {}).get("message", "")
    except ValueError:
        return ""


def _extract(r):
    candidates = r.json().get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts).strip()


def gemini_generate(key, system, contents, timeout=60):
    """Call Gemini. Retries when the server is busy, then tries a fallback model.

    contents is a list like [{"role": "user", "parts": [{"text": "..."}]}].
    Raises RuntimeError with a readable message if everything fails.
    """
    first_error = None

    for index, model in enumerate(_models()):
        tries = 3 if index == 0 else 2
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

        for attempt in range(tries):
            try:
                r = requests.post(
                    url,
                    headers={"x-goog-api-key": key, "content-type": "application/json"},
                    json={
                        "system_instruction": {"parts": [{"text": system}]},
                        "contents": contents,
                    },
                    timeout=timeout,
                )
            except requests.Timeout:
                first_error = first_error or "The AI is taking too long right now. Please try again in a minute."
                break  # go to the next model instead of waiting again
            except requests.RequestException as exc:
                # Also happens when a busy server drops the connection, so retry a few times
                print(f"[ai_client] network problem with {model}: {exc!r}")
                first_error = first_error or (
                    f"Could not reach the AI service ({type(exc).__name__}). "
                    "Check your internet connection or try again in a minute."
                )
                if attempt < tries - 1:
                    time.sleep(1.5 * (attempt + 1))
                continue

            if r.status_code == 200:
                text = _extract(r)
                if text:
                    return text
                first_error = first_error or "Gemini returned an empty response. Try rewording your prompt."
                break

            first_error = first_error or f"Gemini error ({r.status_code}). {_error_text(r)}".strip()
            if r.status_code in RETRY_CODES:
                if attempt < tries - 1:
                    time.sleep(1.5 * (attempt + 1))
                continue
            break  # errors like 400, 403, 404 will not fix themselves on retry

    raise RuntimeError(first_error or "The AI service did not respond. Try again.")