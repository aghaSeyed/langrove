from __future__ import annotations

from datetime import date

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from telegram import Bot

from app.config import get_settings
from app.db.models import Flashcard, User, LLMJob
from app.db.session import db_session


async def send_daily_notifications(bot: Bot) -> None:
	with db_session() as db:
		users = db.scalars(select(User)).all()
		for user in users:
			due = db.query(Flashcard).filter(Flashcard.user_id == user.id, Flashcard.next_review <= date.today()).count()
			if due > 0:
				try:
					await bot.send_message(chat_id=user.telegram_id, text=f"You have {due} cards due. Use /review to study.")
				except Exception:
					# Ignore failures (user blocked bot, etc.)
					pass


def start_scheduler(bot: Bot) -> AsyncIOScheduler:
	settings = get_settings()
	scheduler = AsyncIOScheduler(timezone=settings.TIMEZONE)
	scheduler.add_job(send_daily_notifications, "cron", hour=settings.SCHEDULER_DAILY_HOUR, args=[bot])
	# Background job: process queued LLM jobs periodically
	scheduler.add_job(process_llm_jobs, "interval", minutes=2, args=[bot])
	scheduler.start()
	return scheduler


async def process_llm_jobs(bot: Bot) -> None:
	with db_session() as db:
		jobs = db.query(LLMJob).filter(LLMJob.status == "queued").order_by(LLMJob.created_at.asc()).limit(5).all()
		for job in jobs:
			job.status = "processing"
			db.commit()
			# Currently we rely on handlers calling LLM directly; here we could retry failed LLM calls
			# Placeholder: mark as failed to avoid infinite loop
			job.status = "failed"
			job.error = job.error or "Processor not implemented"
			db.commit()


