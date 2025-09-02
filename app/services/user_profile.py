from __future__ import annotations

from datetime import date, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db.models import Review, Flashcard, User


def compute_user_level_score(db: Session, user: User) -> float:
	reviews = db.scalars(
		select(Review).join(Flashcard).where(Flashcard.user_id == user.id)
	).all()
	if not reviews:
		return user.level_score
	# Recent performance weighs more (last 50 reviews)
	recent = reviews[-50:]
	correct = sum(1 for r in recent if r.score >= 3)
	rate = correct / len(recent)
	# Blend with existing score for stability
	new_score = 0.7 * user.level_score + 0.3 * rate
	return max(0.0, min(1.0, new_score))


def update_streaks_for_today(db: Session, user: User, studied_today: bool) -> None:
	today = date.today()
	if user.last_streak_date == today:
		return
	if studied_today:
		if user.last_streak_date == today - timedelta(days=1):
			user.current_streak += 1
		else:
			user.current_streak = 1
		user.longest_streak = max(user.longest_streak, user.current_streak)
		user.last_streak_date = today
		return
	# If not studied today, do not change streaks here
