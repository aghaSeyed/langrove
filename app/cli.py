from __future__ import annotations

from app.bot.handlers import build_application
from app.logging_config import configure_logging


def main() -> None:
	configure_logging()
	application = build_application()
	# python-telegram-bot v21 recommends the synchronous helper
	application.run_polling()


if __name__ == "__main__":
	main()


