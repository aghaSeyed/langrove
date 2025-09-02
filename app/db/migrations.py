from __future__ import annotations

from typing import Set

from sqlalchemy.engine import Engine


def _get_sqlite_columns(engine: Engine, table_name: str) -> Set[str]:
	with engine.connect() as conn:
		rows = conn.exec_driver_sql(f"PRAGMA table_info({table_name})").fetchall()
		return {r[1] for r in rows}  # (cid, name, type, ...)


def _sqlite_add_column(engine: Engine, table: str, ddl: str) -> None:
	with engine.connect() as conn:
		conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {ddl}")


def _migrate_sqlite(engine: Engine) -> None:
	# users: add streak/goal/level columns if missing
	user_cols = _get_sqlite_columns(engine, "users")
	if "daily_goal" not in user_cols:
		_sqlite_add_column(engine, "users", "daily_goal INTEGER DEFAULT 10")
	if "current_streak" not in user_cols:
		_sqlite_add_column(engine, "users", "current_streak INTEGER DEFAULT 0")
	if "longest_streak" not in user_cols:
		_sqlite_add_column(engine, "users", "longest_streak INTEGER DEFAULT 0")
	if "last_streak_date" not in user_cols:
		_sqlite_add_column(engine, "users", "last_streak_date DATE")
	if "level_score" not in user_cols:
		_sqlite_add_column(engine, "users", "level_score FLOAT DEFAULT 0.5")
	if "ielts_target_band" not in user_cols:
		_sqlite_add_column(engine, "users", "ielts_target_band INTEGER")

	# flashcards: add card_type
	card_cols = _get_sqlite_columns(engine, "flashcards")
	if "card_type" not in card_cols:
		_sqlite_add_column(engine, "flashcards", "card_type VARCHAR(32) DEFAULT 'basic'")


def run_migrations(engine: Engine) -> None:
	if engine.dialect.name == "sqlite":
		_migrate_sqlite(engine)


