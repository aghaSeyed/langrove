from functools import lru_cache
import re
import json
from pydantic import BaseModel, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
	model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False)

	# Telegram
	TELEGRAM_BOT_TOKEN: str

	# Database
	DATABASE_URL: str = "sqlite:////data/app.db"

	# LLM / Ollama
	OLLAMA_BASE_URL: str = "http://ollama:11434"
	OLLAMA_MODEL_NAME: str = "llama3.1:8b"
	OLLAMA_TEMPERATURE: float = 0.2

	# Access control & limits
	ALLOWED_USERNAMES: list[str] = []
	DAILY_ADD_LIMIT_DEFAULT: int = 20
	USER_DAILY_LIMITS: dict[str, int] = {}

	# Scheduler / Notifications
	SCHEDULER_DAILY_HOUR: int = 9
	TIMEZONE: str = "UTC"

	# Misc
	DEBUG: bool = False
	LOG_DIR: str = "/data/logs"
	LOG_LEVEL: str = "INFO"

	@field_validator("ALLOWED_USERNAMES", mode="before")
	@classmethod
	def parse_allowed_usernames(cls, v):
		if v is None:
			return []
		if isinstance(v, list):
			return v
		if isinstance(v, str):
			v = v.strip()
			if not v:
				return []
			# Try JSON array first
			if v.startswith("["):
				try:
					return json.loads(v)
				except Exception:
					# Fallback: strip brackets and split on common separators
					v2 = v.strip().lstrip("[").rstrip("]")
					parts = [p.strip().strip('"').strip("'") for p in re.split(r"[;,\s]+", v2) if p.strip()]
					return parts
			# Fallback: comma/semicolon/whitespace-separated list
			return [p.strip() for p in re.split(r"[;,\s]+", v) if p.strip()]
		return v

	@field_validator("USER_DAILY_LIMITS", mode="before")
	@classmethod
	def parse_user_daily_limits(cls, v):
		if v in (None, ""):
			return {}
		if isinstance(v, dict):
			return v
		if isinstance(v, str):
			v = v.strip()
			if not v:
				return {}
			# Try JSON object first
			# Try JSON object first
			try:
				return json.loads(v)
			except Exception:
				# Accept simple k:v,k:v string format
				result: dict[str, int] = {}
				for pair in re.split(r"[;\s,]+", v):
					if not pair:
						continue
					if ":" not in pair:
						continue
					k, val = pair.split(":", 1)
					k = k.strip().strip('"').strip("'")
					try:
						result[k] = int(val)
					except Exception:
						continue
				return result
		return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
	"""Return cached application settings."""
	return Settings()  # type: ignore[arg-type]


class FlashcardContent(BaseModel):
	term: str
	definitions: list[str]
	examples: list[str]
	grammar_notes: str | None = None


