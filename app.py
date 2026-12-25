import os
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps

import requests
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

from ai_client import gemini_generate

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "app.db")
MODEL = os.getenv("AI_MODEL", "claude-sonnet-5-5")

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-in-env")

from voice import voice_bp  # noqa: E402

app.register_blueprint(voice_bp)

# id: (label, instruction given to the AI)
CONTENT_TYPES = {
    "blog_post": ("Blog post", "a blog post with a title, a short intro, clear sections with headings and a closing paragraph"),
    "social_caption": ("Social media caption", "a short social media caption with a hook in the first line and a few fitting hashtags"),
    "email": ("Email", "an email with a subject line, greeting, body and sign-off"),
    "product_description": ("Product description", "a product description that explains the benefits clearly, followed by 3 to 5 key features"),
    "ad_copy": ("Ad copy", "ad copy with a headline, a short body and a call to action"),
    "video_script": ("Video script", "a video script split into scenes, with spoken lines and short visual notes"),
    "linkedin_post": ("LinkedIn post", "a LinkedIn post with a strong opening line, short paragraphs and a closing question"),
    "essay": ("Essay", "a structured essay with an introduction, body paragraphs and a conclusion"),
}
TONES = ["Professional", "Friendly", "Casual", "Persuasive", "Funny", "Formal", "Inspirational"]
LANGUAGES = ["English", "Hindi", "Hinglish", "Spanish", "French", "German", "Portuguese", "Arabic"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS generations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    content_type TEXT NOT NULL,
    prompt TEXT NOT NULL,
    tone TEXT NOT NULL,
    language TEXT NOT NULL,
    output TEXT NOT NULL,
    words INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
);
CREATE INDEX IF NOT EXISTS idx_gen_user ON generations (user_id, created_at);
"""


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def now_str():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def err(message, code=400):
    return jsonify({"error": message}), code


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "uid" not in session:
            return err("Please log in to continue.", 401)
        return fn(*args, **kwargs)

    return wrapper


# ---------- AI ----------

def demo_text(ctype, prompt, tone, language):
    label = CONTENT_TYPES[ctype][0]
    return (
        f"[Demo mode] {label} in a {tone.lower()} tone ({language})\n\n"
        f"Topic: {prompt}\n\n"
        "No API key found, so this is placeholder text. Add GEMINI_API_KEY (free) or "
        "ANTHROPIC_API_KEY to your .env file and restart the server to get real AI output.\n\n"
        "Everything else (history, search, copy, download, analytics) works the same "
        "in demo mode, so you can test the whole app."
    )


def has_ai_key():
    return bool(os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("ANTHROPIC_API_KEY", "").strip())


def build_system(ctype, tone, language):
    return (
        "You are an experienced content writer. "
        f"Write {CONTENT_TYPES[ctype][1]}. "
        f"Use a {tone.lower()} tone and write in {language}. "
        "Return only the finished content with no preamble and no closing remarks."
    )


def call_gemini(key, system, prompt):
    return gemini_generate(key, system, [{"role": "user", "parts": [{"text": prompt}]}], timeout=60)


def call_anthropic(key, system, prompt):
    try:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": MODEL,
                "max_tokens": 1500,
                "system": system,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=90,
        )
    except requests.RequestException:
        raise RuntimeError("Could not reach the AI service. Check your internet connection.")

    if r.status_code != 200:
        detail = ""
        try:
            detail = r.json().get("error", {}).get("message", "")
        except ValueError:
            pass
        raise RuntimeError(f"AI service error ({r.status_code}). {detail}".strip())

    parts = r.json().get("content", [])
    text = "".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
    if not text:
        raise RuntimeError("The AI returned an empty response. Try again.")
    return text


def call_ai(ctype, prompt, tone, language):
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    system = build_system(ctype, tone, language)
    if gemini_key:
        return call_gemini(gemini_key, system, prompt)
    if anthropic_key:
        return call_anthropic(anthropic_key, system, prompt)
    return demo_text(ctype, prompt, tone, language)


# ---------- Pages ----------

@app.get("/")
def index():
    return send_from_directory(os.path.join(BASE_DIR, "static"), "index.html")


# ---------- Auth ----------

@app.post("/api/signup")
def signup():
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or "").strip()
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""
    if not name or "@" not in email or len(password) < 6:
        return err("Enter your name, a valid email and a password of at least 6 characters.")
    db = get_db()
    try:
        db.execute(
            "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (name, email, generate_password_hash(password), now_str()),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return err("That email is already registered. Try logging in.", 409)
    return jsonify({"ok": True})


@app.post("/api/login")
def login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""
    user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        return err("Wrong email or password.", 401)
    session.clear()
    session["uid"] = user["id"]
    return jsonify({"ok": True})


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/me")
@login_required
def me():
    user = get_db().execute("SELECT id, name, email FROM users WHERE id = ?", (session["uid"],)).fetchone()
    if not user:
        session.clear()
        return err("Please log in to continue.", 401)
    return jsonify(
        {
            "user": dict(user),
            "demo_mode": not has_ai_key(),
            "options": {
                "types": [{"id": k, "label": v[0]} for k, v in CONTENT_TYPES.items()],
                "tones": TONES,
                "languages": LANGUAGES,
            },
        }
    )


# ---------- Generation ----------

def get_generation(db, gid, uid):
    row = db.execute("SELECT * FROM generations WHERE id = ? AND user_id = ?", (gid, uid)).fetchone()
    return dict(row) if row else None


@app.post("/api/generate")
@login_required
def generate():
    d = request.get_json(silent=True) or {}
    ctype = d.get("content_type")
    tone = d.get("tone")
    language = d.get("language")
    prompt = (d.get("prompt") or "").strip()

    if ctype not in CONTENT_TYPES or tone not in TONES or language not in LANGUAGES:
        return err("Pick a valid content type, tone and language.")
    if not 3 <= len(prompt) <= 2000:
        return err("Write between 3 and 2000 characters in the prompt box.")

    try:
        output = call_ai(ctype, prompt, tone, language)
    except RuntimeError as e:
        return err(str(e), 502)

    db = get_db()
    uid = session["uid"]
    words = len(output.split())
    gid = None

    replace_id = d.get("replace_id")
    if replace_id and get_generation(db, replace_id, uid):
        db.execute(
            "UPDATE generations SET content_type=?, prompt=?, tone=?, language=?, output=?, words=? "
            "WHERE id=? AND user_id=?",
            (ctype, prompt, tone, language, output, words, replace_id, uid),
        )
        gid = replace_id
    else:
        cur = db.execute(
            "INSERT INTO generations (user_id, content_type, prompt, tone, language, output, words, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (uid, ctype, prompt, tone, language, output, words, now_str()),
        )
        gid = cur.lastrowid
    db.commit()
    return jsonify(get_generation(db, gid, uid))


# ---------- History ----------

@app.get("/api/history")
@login_required
def history():
    q = (request.args.get("q") or "").strip()
    ctype = (request.args.get("type") or "").strip()
    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), 100)
    except ValueError:
        limit = 50

    sql = "SELECT * FROM generations WHERE user_id = ?"
    params = [session["uid"]]
    if q:
        sql += " AND (prompt LIKE ? OR output LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    if ctype:
        sql += " AND content_type = ?"
        params.append(ctype)
    sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
    params.append(limit)

    rows = get_db().execute(sql, params).fetchall()
    return jsonify([dict(r) for r in rows])


@app.put("/api/history/<int:gid>")
@login_required
def update_history(gid):
    d = request.get_json(silent=True) or {}
    output = (d.get("output") or "").strip()
    if not output:
        return err("The content can't be empty.")
    db = get_db()
    if not get_generation(db, gid, session["uid"]):
        return err("Not found.", 404)
    db.execute(
        "UPDATE generations SET output = ?, words = ? WHERE id = ? AND user_id = ?",
        (output, len(output.split()), gid, session["uid"]),
    )
    db.commit()
    return jsonify(get_generation(db, gid, session["uid"]))


@app.delete("/api/history/<int:gid>")
@login_required
def delete_history(gid):
    db = get_db()
    db.execute("DELETE FROM generations WHERE id = ? AND user_id = ?", (gid, session["uid"]))
    db.commit()
    return jsonify({"ok": True})


# ---------- Analytics ----------

@app.get("/api/analytics")
@login_required
def analytics():
    db = get_db()
    uid = session["uid"]
    totals = db.execute(
        "SELECT COUNT(*) AS c, COALESCE(SUM(words), 0) AS w FROM generations WHERE user_id = ?", (uid,)
    ).fetchone()
    by_type = [
        dict(r)
        for r in db.execute(
            "SELECT content_type, COUNT(*) AS count FROM generations WHERE user_id = ? "
            "GROUP BY content_type ORDER BY count DESC",
            (uid,),
        )
    ]

    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=6)).strftime("%Y-%m-%d")
    counts = {
        r["d"]: r["c"]
        for r in db.execute(
            "SELECT substr(created_at, 1, 10) AS d, COUNT(*) AS c FROM generations "
            "WHERE user_id = ? AND created_at >= ? GROUP BY d",
            (uid, start),
        )
    }
    daily = []
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        daily.append({"label": day.strftime("%a"), "count": counts.get(day.strftime("%Y-%m-%d"), 0)})

    return jsonify(
        {
            "total": totals["c"],
            "words": totals["w"],
            "week": sum(x["count"] for x in daily),
            "by_type": by_type,
            "daily": daily,
        }
    )


init_db()

if __name__ == "__main__":
    import threading
    import webbrowser

    # Open the browser once (skip the reloader's second process)
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        threading.Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()

    app.run(host="127.0.0.1", port=5000, debug=True)