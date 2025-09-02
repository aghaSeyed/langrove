from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.orm import Session
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import Application, CallbackContext, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from app.config import get_settings
from app.db.models import Flashcard, Review, User
from app.db.session import db_session
from app.services.llm import generate_flashcard_content, generate_grammar_drills, extract_candidates_from_text
from app.services.sm2 import update_sm2_schedule
from app.services.user_profile import compute_user_level_score, update_streaks_for_today
import html as html_lib
from app.scheduler.notify import start_scheduler


async def _post_init(app: Application) -> None:
	# Start daily notification scheduler when the bot is initialized
	start_scheduler(app.bot)


def build_application() -> Application:
	settings = get_settings()
	app = (
		Application.builder()
		.token(settings.TELEGRAM_BOT_TOKEN)
		.post_init(_post_init)
		.build()
	)

	app.add_handler(CommandHandler("start", start))
	app.add_handler(CommandHandler("help", help_cmd))
	app.add_handler(CommandHandler("add", add))
	app.add_handler(CommandHandler("review", review))
	app.add_handler(CommandHandler("stats", stats))
	app.add_handler(CommandHandler("limit", limit_cmd))
	app.add_handler(CommandHandler("drill", drill))
	app.add_handler(CommandHandler("setband", set_band))
	app.add_handler(CallbackQueryHandler(review_callback))
	app.add_handler(MessageHandler(filters.FORWARDED, forwarded_message))

	return app


def _allowed_usernames() -> set[str]:
	settings = get_settings()
	allowed = settings.ALLOWED_USERNAMES
	if isinstance(allowed, str):
		allowed = [p.strip() for p in allowed.split(",") if p.strip()]
	return set(allowed or [])


def _is_authorized(telegram_username: str | None) -> bool:
	allowed = _allowed_usernames()
	if not allowed:
		return True
	return bool(telegram_username and telegram_username in allowed)


def _user_daily_limit(username: str | None) -> int:
	settings = get_settings()
	return settings.USER_DAILY_LIMITS.get(username or "", settings.DAILY_ADD_LIMIT_DEFAULT)


def _count_added_today(db, user_id: int) -> int:
	start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
	return (
		db.query(Flashcard)
		.filter(Flashcard.user_id == user_id, Flashcard.created_at >= start)
		.count()
	)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	user = update.effective_user
	if not user:
		return
	with db_session() as db:
		db_user = db.scalar(select(User).where(User.telegram_id == user.id))
		if not db_user:
			db_user = User(telegram_id=user.id, username=user.username)
			db.add(db_user)
			db.commit()

	if not _is_authorized(user.username):
		await update.message.reply_text("Access restricted. Your username is not authorized.")
		return

	await update.message.reply_text(
		"Welcome to LangRove!\n" "Use /add <text> to create a flashcard, /review to study, /stats for progress."
	)


async def add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	message = update.message
	user = update.effective_user
	if not message or not user:
		return
	if not _is_authorized(user.username):
		await message.reply_text("Access restricted. Your username is not authorized.")
		return
	text = message.text.split(" ", 1)
	if len(text) < 2 or not text[1].strip():
		await message.reply_text("Usage: /add <word or phrase>")
		return
	query_text = text[1].strip()

	await message.reply_text("Processing with LLM... please wait ⏳")
	# Pass user level and IELTS band for tailored difficulty
	ielts_band = None
	level_score = None
	with db_session() as db_info:
		db_user_info = db_info.scalar(select(User).where(User.telegram_id == user.id))
		if db_user_info:
			ielts_band = db_user_info.ielts_target_band
			level_score = db_user_info.level_score
	content = await generate_flashcard_content(query_text, level_score=level_score, ielts_band=ielts_band)

	with db_session() as db:
		db_user = db.scalar(select(User).where(User.telegram_id == user.id))
		if not db_user:
			db_user = User(telegram_id=user.id, username=user.username)
			db.add(db_user)
			db.flush()

		# Daily quota check (UTC day)
		limit = _user_daily_limit(user.username)
		added_today = _count_added_today(db, db_user.id)
		if added_today >= limit:
			await message.reply_text(f"Daily add limit reached ({limit}). Try again tomorrow.")
			return

		card = Flashcard(
			user_id=db_user.id,
			term=content.term,
			definitions=content.definitions,
			examples=content.examples,
			grammar_notes=content.grammar_notes,
		)
		db.add(card)
		db.commit()

	await message.reply_text(f"Added card for: {content.term}")


def _format_front(card: Flashcard) -> str:
	return f"<b>{card.term}</b>"


def _format_back(card: Flashcard) -> str:
	defs = "\n".join(f"- {d}" for d in card.definitions)
	ex = "\n".join(f"• {e}" for e in card.examples)
	gram = f"\nGrammar: {card.grammar_notes}" if card.grammar_notes else ""
	return f"<b>{card.term}</b>\n\nDefinitions:\n{defs}\n\nExamples:\n{ex}{gram}"


async def review(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	user = update.effective_user
	if not user:
		return
	if not _is_authorized(user.username):
		await update.message.reply_text("Access restricted. Your username is not authorized.")
		return
	with db_session() as db:
		db_user = db.scalar(select(User).where(User.telegram_id == user.id))
		if not db_user:
			await update.message.reply_text("No user found. Use /start first.")
			return

		card = db.scalar(
			select(Flashcard)
			.where(Flashcard.user_id == db_user.id, Flashcard.next_review <= date.today())
			.order_by(Flashcard.next_review.asc())
		)

		if not card:
			await update.message.reply_text("No cards due right now. 🎉")
			return

		keyboard = [[InlineKeyboardButton("Show Answer", callback_data=f"show:{card.id}")]]
		await update.message.reply_text(_format_front(card), parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(keyboard))


async def review_callback(update: Update, context: CallbackContext) -> None:
	query = update.callback_query
	if not query:
		return
	await query.answer()

	data = query.data or ""
	action, _, payload = data.partition(":")

	with db_session() as db:
		if action == "show":
			card = db.get(Flashcard, int(payload))
			if not card:
				await query.edit_message_text("Card not found")
				return
			# Show back and scoring buttons
			keyboard = [
				[
					InlineKeyboardButton("0", callback_data=f"score:0:{card.id}"),
					InlineKeyboardButton("1", callback_data=f"score:1:{card.id}"),
					InlineKeyboardButton("2", callback_data=f"score:2:{card.id}"),
					InlineKeyboardButton("3", callback_data=f"score:3:{card.id}"),
					InlineKeyboardButton("4", callback_data=f"score:4:{card.id}"),
					InlineKeyboardButton("5", callback_data=f"score:5:{card.id}"),
				]
			]
			await query.edit_message_text(_format_back(card), parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(keyboard))
		elif action == "score":
			# payload format: "<score>:<card_id>"
			score_str, _, card_id_str = payload.partition(":")
			if not (score_str and card_id_str):
				await query.edit_message_text("Invalid score payload")
				return
			score = int(score_str)
			card = db.get(Flashcard, int(card_id_str))
			if not card:
				await query.edit_message_text("Card not found")
				return
			update_sm2_schedule(card, score)
			db.add(Review(flashcard_id=card.id, score=score))
			db.commit()
			# update streak and level after successful review interaction
			db_user = db.get(User, card.user_id)
			if db_user:
				db_user.level_score = compute_user_level_score(db, db_user)
				update_streaks_for_today(db, db_user, studied_today=True)
				db.commit()
			await query.edit_message_text("Recorded. Use /review for next.")


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	user = update.effective_user
	if not user:
		return
	if not _is_authorized(user.username):
		await update.message.reply_text("Access restricted. Your username is not authorized.")
		return
	with db_session() as db:
		db_user = db.scalar(select(User).where(User.telegram_id == user.id))
		if not db_user:
			await update.message.reply_text("No user found. Use /start first.")
			return

		total = db.query(Flashcard).filter(Flashcard.user_id == db_user.id).count()
		due = db.query(Flashcard).filter(Flashcard.user_id == db_user.id, Flashcard.next_review <= date.today()).count()
		all_reviews = db.query(Review).join(Flashcard).filter(Flashcard.user_id == db_user.id).all()
		success = sum(1 for r in all_reviews if r.score >= 3)
		rate = round(100 * success / len(all_reviews), 1) if all_reviews else 0.0

		goal = db_user.daily_goal
		today_count = db.query(Review).join(Flashcard).filter(Flashcard.user_id == db_user.id, Review.review_date >= datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)).count()
		streak = db_user.current_streak
		msg = f"Cards: {total}\nDue: {due}\nSuccess rate: {rate}%\n"
		msg += f"Today's goal: {today_count}/{goal}\nStreak: {streak} (Longest {db_user.longest_streak})"
		await update.message.reply_text(msg)


async def drill(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	user = update.effective_user
	if not user:
		return
	if not _is_authorized(user.username):
		await update.message.reply_text("Access restricted. Your username is not authorized.")
		return
	message = update.message
	if not message:
		return
	parts = message.text.split(" ", 1)
	if len(parts) < 2 or not parts[1].strip():
		await message.reply_text("Usage: /drill <grammar pattern>")
		return
	pattern = parts[1].strip()
	await message.reply_text("Generating drills... ⏳")
	drills = await generate_grammar_drills(pattern, num=5)
	if not drills:
		await message.reply_text("Couldn't generate drills right now.")
		return
	# Use Telegram spoiler formatting for answers with HTML parse mode
	parts = []
	for d in drills:
		q = html_lib.escape(str(d.get('prompt', '')))
		a = html_lib.escape(str(d.get('answer', '')))
		parts.append(f"Q: {q}\nA: <span class=\"tg-spoiler\">{a}</span>")
	text = "\n\n".join(parts)
	await message.reply_text(text[:4000], parse_mode=ParseMode.HTML)


async def forwarded_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	user = update.effective_user
	if not user:
		return
	if not _is_authorized(user.username):
		return
	msg = update.message
	if not msg or not msg.text:
		return
	cands = await extract_candidates_from_text(msg.text)
	if not cands:
		return
	await msg.reply_text("Candidates:\n- " + "\n- ".join(cands))


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	user = update.effective_user
	if not user:
		return
	if not _is_authorized(user.username):
		await update.message.reply_text("Access restricted. Your username is not authorized.")
		return
	with db_session() as db:
		db_user = db.scalar(select(User).where(User.telegram_id == user.id))
		limit = _user_daily_limit(user.username)
		added_today = _count_added_today(db, db_user.id) if db_user else 0
		remaining = max(0, limit - added_today)
	await update.message.reply_text(
		"Commands:\n"
		"/add <text> – create a flashcard\n"
		"/review – review due cards\n"
		"/stats – progress summary\n"
		"/limit – show remaining adds today\n"
		"/setband <5-9> – set your target IELTS band\n"
		"/drill <pattern> – generate cloze drills (answers hidden)\n"
		"(Forward any message to extract candidate terms)\n\n"
		f"Daily limit: {limit}, remaining today: {remaining}"
	)


async def limit_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	user = update.effective_user
	if not user:
		return
	if not _is_authorized(user.username):
		await update.message.reply_text("Access restricted. Your username is not authorized.")
		return
	with db_session() as db:
		db_user = db.scalar(select(User).where(User.telegram_id == user.id))
		limit = _user_daily_limit(user.username)
		added_today = _count_added_today(db, db_user.id) if db_user else 0
		remaining = max(0, limit - added_today)
	await update.message.reply_text(f"You can add {remaining} more cards today (limit {limit}).")


async def set_band(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
	user = update.effective_user
	if not user:
		return
	if not _is_authorized(user.username):
		await update.message.reply_text("Access restricted. Your username is not authorized.")
		return
	message = update.message
	if not message:
		return
	parts = message.text.split(" ", 1)
	if len(parts) < 2 or not parts[1].strip():
		await message.reply_text("Usage: /setband <5-9>")
		return
	try:
		band = int(parts[1].strip())
	except Exception:
		await message.reply_text("Please provide a number, e.g., /setband 7")
		return
	if band < 4 or band > 9:
		await message.reply_text("Band must be between 4 and 9.")
		return
	with db_session() as db:
		db_user = db.scalar(select(User).where(User.telegram_id == user.id))
		if not db_user:
			db_user = User(telegram_id=user.id, username=user.username)
			db.add(db_user)
			db.flush()
		db_user.ielts_target_band = band
		db.commit()
	await message.reply_text(f"Set IELTS target band to {band}.")


