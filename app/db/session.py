from __future__ import annotations

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session

from app.config import get_settings


class Base(DeclarativeBase):
	pass


def _create_engine_url() -> str:
	settings = get_settings()
	return settings.DATABASE_URL


def _create_engine():
	url = _create_engine_url()
	connect_args = {}
	if url.startswith("sqlite"):
		# Needed for SQLite when used across threads in the bot/scheduler
		connect_args = {"check_same_thread": False}
	return create_engine(url, echo=False, future=True, connect_args=connect_args)


engine = _create_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, future=True)


def get_db() -> Generator[Session, None, None]:
	"""FastAPI dependency to provide a DB session."""
	db = SessionLocal()
	try:
		yield db
	finally:
		db.close()


@contextmanager
def db_session() -> Generator[Session, None, None]:
	"""Context manager for non-FastAPI components (bot, scheduler)."""
	session = SessionLocal()
	try:
		yield session
		session.commit()
	except Exception:
		session.rollback()
		raise
	finally:
		session.close()


