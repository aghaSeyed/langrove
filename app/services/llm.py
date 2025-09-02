from __future__ import annotations

import json
import re
from typing import Any, Dict

import httpx

from app.config import FlashcardContent, get_settings
import logging

logger = logging.getLogger(__name__)


SYSTEM_INSTRUCTIONS = (
	"You are an English learning assistant. Given a user input (word, phrase, idiom, or grammar structure), "
	"produce ONLY valid JSON with the following schema: "
	"{\n  \"term\": str,\n  \"definitions\": [str, ...],\n  \"examples\": [str, ...],\n  \"grammar_notes\": str\n}\n"
	"Ensure definitions are clear and concise. Provide 2-3 diverse example sentences. "
	"If grammar_notes are not applicable, use an empty string. Do not include extra commentary."
)


def _build_prompt(user_text: str) -> str:
	return f"{SYSTEM_INSTRUCTIONS}\n\nUser input: {user_text}\n\nReturn ONLY the JSON."


def _extract_json(text: str) -> Dict[str, Any]:
	"""Attempt to extract a JSON object from a raw model response."""
	# Try direct parse first
	try:
		return json.loads(text)
	except Exception:
		pass

	# Fallback: find the first {...} block
	match = re.search(r"\{[\s\S]*\}", text)
	if not match:
		raise ValueError("Model response did not contain JSON.")
	return json.loads(match.group(0))


def _extract_json_any(text: str):
	"""Extract JSON object or array from a possibly noisy string."""
	try:
		return json.loads(text)
	except Exception:
		pass
	m_arr = re.search(r"\[[\s\S]*\]", text)
	if m_arr:
		try:
			return json.loads(m_arr.group(0))
		except Exception:
			pass
	m_obj = re.search(r"\{[\s\S]*\}", text)
	if m_obj:
		return json.loads(m_obj.group(0))
	raise ValueError("No JSON array or object found in response")


async def generate_flashcard_content(user_text: str, level_score: float | None = None, ielts_band: int | None = None) -> FlashcardContent:
	settings = get_settings()
	url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate"
	band_hint = f"Target IELTS band: {ielts_band}. " if ielts_band else ""
	level_hint = f"User level score (0-1): {round(level_score,2)}. " if level_score is not None else ""
	prompt = (
		f"{band_hint}{level_hint}" + _build_prompt(user_text) +
		"\nAdjust word choice and example complexity to match the target IELTS band and user level."
	)

	payload = {
		"model": settings.OLLAMA_MODEL_NAME,
		"prompt": prompt,
		"stream": False,
		"options": {"temperature": settings.OLLAMA_TEMPERATURE},
	}

	async with httpx.AsyncClient(timeout=120) as client:
		try:
			resp = await client.post(url, json=payload)
			if resp.status_code >= 400:
				logger.error("Ollama HTTP %s: %s", resp.status_code, resp.text[:1000])
			resp.raise_for_status()
			data = resp.json()
			logger.info("Ollama generate: status=%s keys=%s", resp.status_code, list(data.keys()))
			# Ollama returns { response: "...", ... }
			raw = data.get("response") or data
			parsed = _extract_json(raw if isinstance(raw, str) else json.dumps(raw))
			logger.debug("Ollama raw response: %s", raw if isinstance(raw, str) else json.dumps(raw)[:500])
			content = FlashcardContent(
				term=parsed.get("term", user_text).strip(),
				definitions=[d.strip() for d in parsed.get("definitions", []) if isinstance(d, str)] or [],
				examples=[e.strip() for e in parsed.get("examples", []) if isinstance(e, str)] or [],
				grammar_notes=(parsed.get("grammar_notes") or "").strip() or None,
			)
			return content
		except httpx.HTTPError:
			logger.exception("HTTP error during generate_flashcard_content")
			raise
		except Exception:
			logger.exception("Unexpected error during generate_flashcard_content")
			raise


async def generate_grammar_drills(pattern: str, num: int = 5) -> list[dict]:
	"""Return a list of cloze drills. Each item: { "prompt": str, "answer": str }"""
	settings = get_settings()
	url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate"
	prompt = (
		"You are an English tutor. Create cloze (fill-in-the-blank) drills for the grammar pattern below.\n"
		"FORMAT REQUIREMENTS (strict):\n"
		"- Each item is one sentence with exactly one blank '____'.\n"
		"- Immediately after the blank, put the base infinitive verb in parentheses, e.g., (write).\n"
		"- The 'answer' must be the exact missing phrase that fills the blank (e.g., 'has been studying'), NOT the base verb.\n"
		"- Return ONLY a JSON array of objects: {\"prompt\": str, \"answer\": str}. No backticks, no extra text.\n"
		"Examples:\n"
		"{\"prompt\": \"She ____ (study) English for three years.\", \"answer\": \"has been studying\"}\n"
		"{\"prompt\": \"They ____ (go) to the cinema.\", \"answer\": \"have gone\"}\n"
		f"Pattern: {pattern}\nCount: {num}\n"
	)
	payload = {"model": settings.OLLAMA_MODEL_NAME, "prompt": prompt, "stream": False, "options": {"temperature": 0.1}}
	async with httpx.AsyncClient(timeout=120) as client:
		resp = await client.post(url, json=payload)
		if resp.status_code >= 400:
			logger.error("Ollama HTTP %s (drills): %s", resp.status_code, resp.text[:1000])
		resp.raise_for_status()
		data = resp.json()
		raw = data.get("response") or data
		try:
			text = raw if isinstance(raw, str) else json.dumps(raw)
			arr = _extract_json_any(text)
			if isinstance(arr, dict) and "items" in arr:
				arr = arr.get("items")
			if not isinstance(arr, list):
				logger.error("Parsed drills is not a list: %s", type(arr))
				return []
			items = []
			for x in (arr or []):
				if not isinstance(x, dict):
					continue
				p = str(x.get("prompt", "")).strip()
				a = str(x.get("answer", "")).strip()
				if "____" in p and "(" in p and ")" in p and a:
					items.append({"prompt": p, "answer": a})
			return items
		except Exception:
			logger.exception("Failed to parse drills JSON. Raw: %s", (raw if isinstance(raw, str) else str(raw))[:1000])
			return []


async def extract_candidates_from_text(text: str, max_items: int = 8) -> list[str]:
	"""Extract candidate terms/phrases from arbitrary text."""
	settings = get_settings()
	url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate"
	prompt = (
		"Extract up to N useful English learning items (words/phrases/idioms/grammar) from the text.\n"
		"Return ONLY a JSON array of strings.\n"
		f"N={max_items}\nTEXT:\n{text}\n"
	)
	payload = {"model": settings.OLLAMA_MODEL_NAME, "prompt": prompt, "stream": False, "options": {"temperature": settings.OLLAMA_TEMPERATURE}}
	async with httpx.AsyncClient(timeout=120) as client:
		resp = await client.post(url, json=payload)
		if resp.status_code >= 400:
			logger.error("Ollama HTTP %s (extract): %s", resp.status_code, resp.text[:1000])
		resp.raise_for_status()
		data = resp.json()
		raw = data.get("response") or data
		try:
			s = raw if isinstance(raw, str) else json.dumps(raw)
			arr = _extract_json_any(s)
			if not isinstance(arr, list):
				logger.error("Parsed extract is not a list: %s", type(arr))
				return []
			return [str(x).strip() for x in (arr or []) if isinstance(x, (str, int, float))][:max_items]
		except Exception:
			logger.exception("Failed to parse extraction JSON. Raw: %s", (raw if isinstance(raw, str) else str(raw))[:1000])
			return []


