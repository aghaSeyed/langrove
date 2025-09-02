from __future__ import annotations

from datetime import date, timedelta

from app.db.models import Flashcard


def _clamp_ease_factor(ease_factor: float) -> float:
	return max(1.3, ease_factor)


def update_sm2_schedule(card: Flashcard, score: int, today: date | None = None) -> Flashcard:
	"""Apply the SM-2 algorithm to update the scheduling data of a flashcard.

	Rules:
	- score < 3: reset repetitions to 0 and set interval to 1 day
	- score >= 3: increase repetitions and compute new interval based on ease factor
	- ease factor update formula per SM-2
	"""
	if today is None:
		from datetime import datetime
		today = datetime.utcnow().date()

	quality = max(0, min(5, int(score)))

	if quality < 3:
		card.repetitions = 0
		card.interval = 1
	else:
		if card.repetitions == 0:
			card.interval = 1
		elif card.repetitions == 1:
			card.interval = 6
		else:
			card.interval = int(round(card.interval * card.ease_factor))
		card.repetitions += 1

	# Update ease factor
	new_ease = card.ease_factor + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
	card.ease_factor = _clamp_ease_factor(new_ease)

	card.last_review = today
	card.next_review = today + timedelta(days=card.interval)
	return card


