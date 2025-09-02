from __future__ import annotations

from datetime import datetime, date, timedelta
from typing import List, Optional

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class User(Base):
	__tablename__ = "users"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	telegram_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
	username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
	created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

	# Streaks and goals
	daily_goal: Mapped[int] = mapped_column(Integer, default=10)
	current_streak: Mapped[int] = mapped_column(Integer, default=0)
	longest_streak: Mapped[int] = mapped_column(Integer, default=0)
	last_streak_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

	# Difficulty auto-tuning score (0..1)
	level_score: Mapped[float] = mapped_column(Float, default=0.5)

	# IELTS target band (e.g., 5-9), optional
	ielts_target_band: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

	flashcards: Mapped[List["Flashcard"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Flashcard(Base):
	__tablename__ = "flashcards"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
	term: Mapped[str] = mapped_column(String(512))
	definitions: Mapped[list] = mapped_column(JSON, default=list)
	examples: Mapped[list] = mapped_column(JSON, default=list)
	grammar_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

	# Card type: 'basic' | 'cloze'
	card_type: Mapped[str] = mapped_column(String(32), default="basic")

	# Spaced repetition fields
	repetitions: Mapped[int] = mapped_column(Integer, default=0)
	interval: Mapped[int] = mapped_column(Integer, default=0)  # in days
	ease_factor: Mapped[float] = mapped_column(Float, default=2.5)
	next_review: Mapped[date] = mapped_column(Date, default=lambda: datetime.utcnow().date())
	last_review: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

	created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
	updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

	user: Mapped[User] = relationship(back_populates="flashcards")
	reviews: Mapped[List["Review"]] = relationship(back_populates="flashcard", cascade="all, delete-orphan")


class Review(Base):
	__tablename__ = "reviews"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	flashcard_id: Mapped[int] = mapped_column(ForeignKey("flashcards.id", ondelete="CASCADE"), index=True)
	review_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
	score: Mapped[int] = mapped_column(Integer)

	flashcard: Mapped[Flashcard] = relationship(back_populates="reviews")


class LLMJob(Base):
	__tablename__ = "llm_jobs"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
	job_type: Mapped[str] = mapped_column(String(64))  # add_card | drill | extract
	payload: Mapped[dict] = mapped_column(JSON)
	status: Mapped[str] = mapped_column(String(32), default="queued")  # queued | processing | done | failed
	result: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
	error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
	created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
	updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


