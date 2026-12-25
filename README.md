# PenAI: AI content generator

A small full-stack web app that generates blog posts, emails, captions and more with AI.
Built with Flask, SQLite and plain JavaScript. Runs fully on your own machine.

## Features

- Signup and login (hashed passwords, session cookies)
- Dashboard with usage analytics (totals, words, content by type, last 7 days)
- 8 content types, 7 tones, 8 languages
- Prompt box and AI generation
- Regenerate, edit and save edits
- History with search and type filter
- Copy to clipboard and download as .txt
- Talk to PenAI: voice chat with an animated avatar (Chrome or Edge, browser speech APIs, no extra key)

## Run it locally

You need Python 3.9 or newer.

```bash
# 1. Create and activate a virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set up your environment file
# Windows: copy .env.example .env
# Mac/Linux: cp .env.example .env
# Then open .env and add your ANTHROPIC_API_KEY

# 4. Start the app
python app.py
```

Open http://127.0.0.1:5000 in your browser.

No API key? The app still runs in demo mode with placeholder text, so you can test everything else.

## Project structure

```
app.py            Flask server, database and API routes
voice.py          Voice chat endpoint (blueprint)
static/index.html Page layout
static/style.css  Styles
static/app.js     Frontend logic
static/voice.js   Voice agent and avatar
app.db            SQLite file (created on first run, not committed)
```

## API routes

| Method | Route | Purpose |
|---|---|---|
| POST | /api/signup, /api/login, /api/logout | Auth |
| GET | /api/me | Current user and dropdown options |
| POST | /api/generate | Generate (or regenerate with replace_id) |
| GET | /api/history?q=&type= | List, search and filter |
| PUT, DELETE | /api/history/<id> | Edit or delete |
| GET | /api/analytics | Dashboard numbers |
