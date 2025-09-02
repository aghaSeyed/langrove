from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import FlashcardContent
from app.db.models import Flashcard, User
from app.db.session import get_db
from app.services.llm import generate_flashcard_content


router = APIRouter()


class AddCardRequest(BaseModel):
	telegram_id: int
	text: str


@router.post("/add", response_model=dict)
async def add_card(req: AddCardRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
	user = db.scalar(select(User).where(User.telegram_id == req.telegram_id))
	if not user:
		user = User(telegram_id=req.telegram_id)
		db.add(user)
		db.flush()

	content: FlashcardContent = await generate_flashcard_content(req.text)
	card = Flashcard(
		user_id=user.id,
		term=content.term,
		definitions=content.definitions,
		examples=content.examples,
		grammar_notes=content.grammar_notes,
	)
	db.add(card)
	db.commit()
	db.refresh(card)
	return {"id": card.id, "term": card.term}


