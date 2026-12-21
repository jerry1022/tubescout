"""Heuristic extraction of audience questions from public YouTube comments."""

from __future__ import annotations

import re

QUESTION_MARKS = ("?", "？")
EN_STARTERS = (
    "how to",
    "how do",
    "how can",
    "how does",
    "how did",
    "what is",
    "what are",
    "what's",
    "whats",
    "why ",
    "why's",
    "when ",
    "where ",
    "who ",
    "which ",
    "can you",
    "can i",
    "could you",
    "would you",
    "should i",
    "does anyone",
    "does anybody",
    "anyone know",
    "anybody know",
    "is there",
    "are there",
    "do you",
)
ZH_MARKERS = (
    "怎麼",
    "怎么",
    "如何",
    "為什麼",
    "为什么",
    "為甚麼",
    "为甚么",
    "請問",
    "请问",
    "什麼",
    "什么",
    "哪裡",
    "哪里",
    "哪裏",
    "哪個",
    "哪个",
    "能不能",
    "可不可以",
    "有沒有",
    "有没有",
    "是否",
)
ZH_ENDINGS = ("嗎", "吗", "呢", "麼", "么")
WHITESPACE_RE = re.compile(r"\s+")


def is_viewer_question(text: str) -> bool:
    cleaned = WHITESPACE_RE.sub(" ", (text or "").strip())
    if not cleaned:
        return False
    if any(mark in cleaned for mark in QUESTION_MARKS):
        return True
    lowered = cleaned.lower()
    if any(lowered.startswith(starter) or f" {starter}" in f" {lowered}" for starter in EN_STARTERS):
        return True
    if any(marker in cleaned for marker in ZH_MARKERS):
        return True
    stripped = cleaned.rstrip("。.!！~～ ")
    return stripped.endswith(ZH_ENDINGS)
