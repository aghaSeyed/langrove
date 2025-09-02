from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

from app.config import get_settings


_configured = False


def configure_logging() -> None:
	global _configured
	if _configured:
		return
	settings = get_settings()
	log_dir = os.path.abspath(settings.__dict__.get("LOG_DIR", "/data/logs"))
	os.makedirs(log_dir, exist_ok=True)
	log_file = os.path.join(log_dir, "app.log")

	root = logging.getLogger()
	root.setLevel(settings.__dict__.get("LOG_LEVEL", "INFO"))

	# Console handler
	ch = logging.StreamHandler()
	ch.setLevel(settings.__dict__.get("LOG_LEVEL", "INFO"))
	ch.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))

	# File handler (rotating)
	fh = RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=3)
	fh.setLevel(settings.__dict__.get("LOG_LEVEL", "INFO"))
	fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))

	root.addHandler(ch)
	root.addHandler(fh)

	_configured = True


