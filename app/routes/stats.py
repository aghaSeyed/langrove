from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Flashcard, Review, User
from app.db.session import get_db


router = APIRouter()


@router.get("/user/{telegram_id}")
def get_user_stats(telegram_id: int, db: Session = Depends(get_db)) -> dict:
	user = db.scalar(select(User).where(User.telegram_id == telegram_id))
	if not user:
		raise HTTPException(status_code=404, detail="User not found")

	total_cards = db.scalar(select(func.count()).select_from(Flashcard).where(Flashcard.user_id == user.id)) or 0
	due_today = db.scalar(
		select(func.count()).select_from(Flashcard).where(Flashcard.user_id == user.id, Flashcard.next_review <= date.today())
	) or 0

	# success rate = average of scores>=3 divided by all reviews, simple metric
	all_reviews = db.scalars(select(Review).join(Flashcard).where(Flashcard.user_id == user.id)).all()
	if all_reviews:
		success = sum(1 for r in all_reviews if r.score >= 3)
		success_rate = round(100 * success / len(all_reviews), 1)
	else:
		success_rate = 0.0

	return {
		"total_cards": total_cards,
		"due_today": due_today,
		"success_rate": success_rate,
	}


