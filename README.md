## LangRove – Local English Learning Bot

LangRove is a local-first English learning app that runs a Telegram bot. Users can add words/phrases/idioms/grammar notes, which are transformed into flashcards by a local LLM (Ollama). Reviews are scheduled via the SM-2 algorithm, with daily reminders.

### Features

- Telegram-only interface: `/start`, `/add <text>`, `/review`, `/stats`
- Local LLM via Ollama (LLaMA 3.1 by default)
- SQLite storage by default (PostgreSQL can be used via `DATABASE_URL`)
- SM-2 spaced repetition scheduling
- Daily due-card notifications (APScheduler)

### Architecture

- FastAPI app serves minimal HTTP endpoints
- Telegram bot runs as a separate worker container
- Ollama model served via `ollama` container
- Clean modules: `app/services` (LLM, SM-2), `app/db` (SQLAlchemy), `app/bot` (handlers)

### Prerequisites

- Docker and Docker Compose
- Telegram bot token from BotFather

### Quickstart

1. Copy environment template and edit:

```bash
cp .env.example .env
```

Set `TELEGRAM_BOT_TOKEN`. Optional: change `OLLAMA_MODEL_NAME` and schedule configs.

2. Start services (app, bot, ollama):

```bash
docker compose up --build
```

3. Pull a model inside the Ollama container (first run only):

```bash
docker exec -it ollama ollama pull llama3.1
```

4. Talk to your bot on Telegram:

- `/start` – initialize user
- `/add <text>` – create a card via LLM
- `/review` – review due cards
- `/stats` – view progress (goal & streaks)
  - `/limit` – remaining adds today
  - `/setband <5-9>` – set your target IELTS band
  - `/drill <pattern>` – grammar cloze drills (answers hidden)
  - Forward a message to extract candidate terms

### Local Development (without Docker)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export TELEGRAM_BOT_TOKEN=... # and other env vars as needed
uvicorn app.main:app --reload
python -m app.cli  # starts the bot
```

### Configuration

Environment variables (see `.env.example`):

- `TELEGRAM_BOT_TOKEN` – required
- `DATABASE_URL` – default `sqlite:////data/app.db`
- `OLLAMA_BASE_URL` – default `http://ollama:11434`
- `OLLAMA_MODEL_NAME` – default `llama3.1:8b` (must match `curl http://localhost:11434/api/tags`)
- `SCHEDULER_DAILY_HOUR` – hour (0-23) to send daily reminders
- `TIMEZONE` – e.g., `UTC`
- `DEBUG` – `true/false`

### Database

- Tables: `users`, `flashcards`, `reviews` (SQLAlchemy). Tables auto-create at app startup.
  - Added fields: `users.daily_goal`, `current_streak`, `longest_streak`, `last_streak_date`, `level_score`, `ielts_target_band`; `flashcards.card_type`.
  - A lightweight startup migration adds missing columns to SQLite.

### Notes

- The LLM prompt forces JSON output; a robust extractor handles occasional extra text.
- SM-2 implementation clamps ease factor at 1.3 minimum.
- Access control & limits: set `ALLOWED_USERNAMES` (comma or JSON), `DAILY_ADD_LIMIT_DEFAULT`, and `USER_DAILY_LIMITS` (JSON or `user:limit` pairs). Commands: `/help`, `/limit`.
- User level and IELTS band: `/setband` stores `ielts_target_band`; generation adapts definitions/examples to band and `level_score`.
- Grammar drills: `/drill` produces cloze prompts like `She ____ (study)...` with answers under Telegram spoilers.

### Troubleshooting

- Ollama 404 on `/api/generate`: ensure `OLLAMA_MODEL_NAME` matches tags from `curl http://localhost:11434/api/tags`. Pull missing model via `docker exec -it ollama ollama pull llama3.1:8b`.
- Python 3.13 pip issues: use Python 3.11 locally or run via Docker.
- Inspect DB: open `./data/app.db` in DB Browser for SQLite or run `docker exec -it langrove-bot sqlite3 /data/app.db`.
