"""Structured knowledge fallback for short common-knowledge / definition claims.

2026-11-27 incident: "水的化学式是H2O。" stably produced discovered=6 /
relevant=0 / accepted=0. News RSS only carries time-sensitive reporting, so a
static definitional fact never appears there — no amount of tuning the lexical
relevance gate can manufacture evidence that the news channel does not have.

Wikidata (a structured knowledge graph, NOT user-edited Wikipedia prose, and
not on the source-policy deny-list) is the correct authority for this class of
claim. We query the entity by its subject label and return a compact, verifiable
snippet built from the entity's label / description / core statements. Each hit
carries a real, openable Wikidata URL so it passes the judge's openable-URL
guard and the audit trail stays intact.

This channel is deliberately narrow: it only fires for short definitional
claims, so it cannot flood the evidence pool for ordinary news verification.
"""

from __future__ import annotations

import logging
import re
from typing import List, Dict, Any
from urllib.parse import quote

import httpx

log = logging.getLogger("newsverify.knowledge")

# Patterns that mark a claim as a definition / common-knowledge question.
_DEFINITION_RE = re.compile(
    r"(化学式|分子式|capital|capital of|chemical formula|molecular formula|"
    r"是.*的首都|的首都是|的作者是|written by|author of|发明|invented by|"
    r"位于|located in|的首都|最大.*海洋|largest ocean|highest mountain|最高峰)"
)
# Subject-extraction patterns: capture the head noun before the relation.
_SUBJECT_PATTERNS = [
    r"^(.{1,12}?)的化学式", r"^(.{1,12}?)的分子式",
    r"^(.{1,12}?)的作者", r"^(.{1,12}?)是.*的首都",
    r"^(.{1,12}?)位于", r"^(.{1,12}?) Invented",
    r"chemical formula of (.{1,30})", r"capital of (.{1,30})",
    r"author of (.{1,30})", r"largest ocean", r"highest mountain",
]
# Wikidata properties worth surfacing as a compact evidence snippet.
# (id, zh label, en label)
_PROPS = [
    ("P274", "化学式", "chemical formula"),
    ("P36", "首都", "capital"),
    ("P50", "作者", "author"),
    ("P17", "国家", "country"),
    ("P31", "类型", "instance of"),
    ("P279", "父类", "subclass of"),
    ("P206", "位于", "located in"),
    ("P571", "成立于", "inception"),
]


def _is_definition(claim_text: str) -> bool:
    return bool(_DEFINITION_RE.search(claim_text or ""))


def extract_subject(claim_text: str) -> str:
    """Best-effort extraction of the entity the claim is about."""
    text = (claim_text or "").strip().rstrip("。.？?！!")
    for pat in _SUBJECT_PATTERNS:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            subj = m.group(1).strip()
            if subj and not _is_stopword_subject(subj):
                return subj
    # "largest ocean" -> Pacific Ocean style: fall back to the whole short text
    # with relation words stripped; Wikidata search tolerates extra words.
    cleaned = re.sub(
        r"(是|的|地球上|地球上最大|化学式|分子式|作者|首都|位于|最大|海洋|"
        r"the|is|of|largest|ocean|chemical|formula)", " ", text, flags=re.IGNORECASE
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or text[:20]


def _is_stopword_subject(s: str) -> bool:
    return s in {"什么", "哪个", "谁", "what", "which", "who", "the", "a"}


def _fmt_value(val: Any, lang: str) -> str:
    """Flatten one Wikidata datavalue into a readable token."""
    if not isinstance(val, dict):
        return str(val)
    if "id" in val and "entity-type" in val:
        return str(val["id"])
    if "time" in val:
        return str(val["time"]).lstrip("+")[:10]
    if "amount" in val:
        return str(val["amount"])
    if "text" in val:
        return str(val["text"])
    return str(val)[:80]


async def search_knowledge(claim_text: str, max_results: int = 3) -> List[Dict[str, Any]]:
    """Return structured authority hits for a short definitional claim.

    Returns [] for anything that is not a definition claim or when Wikidata is
    unreachable — failing open is safe here because the ordinary news channel
    still runs in parallel.
    """
    if not _is_definition(claim_text):
        return []
    subject = extract_subject(claim_text)
    if not subject:
        return []
    lang = "zh" if re.search(r"[\u3400-\u9fff]", claim_text) else "en"
    try:
        async with httpx.AsyncClient(timeout=8, headers={"User-Agent": "NewsVerifyFactCheck/0.8"}) as client:
            sr = await client.get(
                "https://www.wikidata.org/w/api.php",
                params={"action": "wbsearchentities", "search": subject,
                        "language": lang, "format": "json", "limit": 3},
            )
            if sr.status_code >= 400:
                return []
            ids = [x["id"] for x in sr.json().get("search", [])[:2] if x.get("id")]
            if not ids:
                return []
            er = await client.get(
                "https://www.wikidata.org/w/api.php",
                params={"action": "wbgetentities", "ids": "|".join(ids),
                        "props": "claims|labels|descriptions",
                        "languages": f"{lang}|en", "format": "json"},
            )
            if er.status_code >= 400:
                return []
            entities = er.json().get("entities", {})
    except Exception as exc:
        log.debug("wikidata lookup failed for %r: %s: %s", subject[:40], type(exc).__name__, str(exc)[:80])
        return []

    hits: List[Dict[str, Any]] = []
    for qid in ids:
        ent = entities.get(qid) or {}
        label = (ent.get("labels", {}).get(lang) or ent.get("labels", {}).get("en") or {}).get("value", qid)
        desc = (ent.get("descriptions", {}).get(lang) or ent.get("descriptions", {}).get("en") or {}).get("value", "")
        parts = [f"{label}（{qid}）"]
        if desc:
            parts.append(desc)
        claims = ent.get("claims", {})
        for pid, zh, en in _PROPS:
            for stmt in claims.get(pid, [])[:2]:
                dv = stmt.get("mainsnak", {}).get("datavalue", {}).get("value")
                text = _fmt_value(dv, lang)
                if text:
                    parts.append(f"{zh if lang == 'zh' else en}: {text}")
        snippet = "；".join(dict.fromkeys(parts))[:600]
        url = f"https://www.wikidata.org/wiki/{qid}"
        hits.append({
            "title": f"{label} — Wikidata 结构化事实",
            "url": url,
            "snippet": snippet,
            "domain": "wikidata.org",
            "discovery": "wikidata_knowledge",
            "published_at": None,
        })
        if len(hits) >= max_results:
            break
    return hits
