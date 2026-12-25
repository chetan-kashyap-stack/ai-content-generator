import os

import requests
from flask import Blueprint, jsonify, request, session

from ai_client import gemini_generate

voice_bp = Blueprint("voice", __name__)

LANGUAGES = ["English", "Hindi", "Hinglish", "Spanish", "French", "German", "Portuguese", "Arabic"]
MAX_TURNS = 12
MAX_CHARS = 1000


def system_prompt(language):
    if language == "Hinglish":
        language = "Hinglish (Hindi written in the English alphabet, mixed with simple English words)"
    return (
        "You are PenAI, a friendly voice assistant inside a content writing app. "
        f"Reply in {language}. "
        "Your answer will be read aloud, so keep it to 2 to 4 short sentences in plain spoken language. "
        "Do not use markdown, bullet points, emojis or symbols. "
        "You can help with writing ideas, content tips and general questions."
    )


def clean_messages(raw):
    out = []
    if not isinstance(raw, list):
        return out
    for m in raw[-MAX_TURNS:]:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        text = str(m.get("content") or "").strip()[:MAX_CHARS]
        if role in ("user", "assistant") and text:
            out.append({"role": role, "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if out and out[-1]["role"] != "user":
        return []
    return out


def error_text(r):
    try:
        return r.json().get("error", {}).get("message", "")
    except ValueError:
        return ""


def gemini_chat(key, system, msgs):
    contents = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
        for m in msgs
    ]
    return gemini_generate(key, system, contents, timeout=40)


def anthropic_chat(key, system, msgs):
    try:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": os.getenv("AI_MODEL", "claude-sonnet-5-5"),
                "max_tokens": 400,
                "system": system,
                "messages": msgs,
            },
            timeout=60,
        )
    except requests.RequestException:
        raise RuntimeError("Could not reach the AI service. Check your internet connection.")
    if r.status_code != 200:
        raise RuntimeError(f"AI service error ({r.status_code}). {error_text(r)}".strip())
    parts = r.json().get("content", [])
    text = "".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
    if not text:
        raise RuntimeError("The AI returned an empty response. Try again.")
    return text


@voice_bp.post("/api/voice-chat")
def voice_chat():
    if "uid" not in session:
        return jsonify({"error": "Please log in to continue."}), 401

    data = request.get_json(silent=True) or {}
    language = data.get("language")
    if language not in LANGUAGES:
        language = "English"
    msgs = clean_messages(data.get("messages"))
    if not msgs:
        return jsonify({"error": "Say or type something first."}), 400

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    system = system_prompt(language)

    try:
        if gemini_key:
            reply = gemini_chat(gemini_key, system, msgs)
        elif anthropic_key:
            reply = anthropic_chat(anthropic_key, system, msgs)
        else:
            reply = (
                "I am in demo mode right now. Add a free Gemini key to your dot env file "
                "and restart the server, then I can answer properly."
            )
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 502

    return jsonify({"reply": reply})