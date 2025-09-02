from __future__ import annotations

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import Base, engine, get_db
from app.db.migrations import run_migrations
from app.routes import cards, stats
from app.logging_config import configure_logging


def create_app() -> FastAPI:
	settings = get_settings()
	app = FastAPI(title="LangRove", debug=settings.DEBUG)

	# Configure logging (file + console)
	configure_logging()

	# Include routers
	app.include_router(cards.router, prefix="/api/cards", tags=["cards"])
	app.include_router(stats.router, prefix="/api/stats", tags=["stats"])

	@app.on_event("startup")
	def on_startup() -> None:
		# Create tables if not exist
		Base.metadata.create_all(bind=engine)
		# Run lightweight migrations (SQLite-safe)
		run_migrations(engine)

	return app


app = create_app()


