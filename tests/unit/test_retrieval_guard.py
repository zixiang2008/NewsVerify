"""Regression tests for the 2026-11-24 retrieval-layer incident."""

from app.ingest.open_web import (
    _google_news_rss_url,
    _is_public_feed,
    _extract_article_id,
)
from app.verification.evidence import is_block_page
from app.verification.judge import judge_claim
from app.verification.llm import LLMClient
from app.verification.knowledge import _is_definition, extract_subject, search_knowledge
from app.verification.search import filter_relevant


def test_google_news_locale_uses_real_ceid():
    url = _google_news_rss_url("Pacific Ocean", "en-US")
    assert "ceid=US:en" in url
    cn = _google_news_rss_url("太平洋", "zh-CN")
    assert "ceid=CN:zh-Hans" in cn


def test_public_rss_feed_exempt_from_site_robots_but_not_html():
    assert _is_public_feed("https://news.google.com/rss/search?q=x")
    assert not _is_public_feed("https://news.google.com/articles/abc")
    assert not _is_public_feed("https://example.com/rss/search?q=x")


def test_extract_google_news_article_id():
    assert _extract_article_id(
        "https://news.google.com/rss/articles/CBMiabc?oc=5") == "CBMiabc"
    assert _extract_article_id("https://www.bbc.com/news") is None


def test_block_page_is_rejected():
    assert is_block_page("Just a moment...", "Just a moment... Enable JavaScript and cookies to continue")
    assert is_block_page("", "Forbidden / You don't have permission to access this resource")
    assert not is_block_page("Pacific Ocean", "The Pacific Ocean is the largest ocean on Earth. " * 20)


def test_relevance_gate_drops_zero_overlap():
    hits = [
        {"title": "Summer Place Apartment Homes", "url": "https://example.com", "snippet": "rentals"},
        {"title": "The Pacific Ocean", "url": "https://www.bbc.com/news", "snippet": "largest ocean on Earth"},
    ]
    kept = filter_relevant("Pacific Ocean largest ocean", hits)
    assert len(kept) == 1 and "Pacific" in kept[0]["title"]


async def test_supported_without_openable_url_is_downgraded(monkeypatch):
    async def _fake(self, system, user, model=None):
        return {
            "label": "supported", "confidence": 0.99, "rationale": "常识",
            "counter_argument": "", "evidence_gaps": [],
            "cited_urls": ["https://not-in-evidence.example"],
        }

    monkeypatch.setattr("app.verification.judge.LLMClient.chat_json", _fake)
    result = await judge_claim("太平洋是地球上最大的海洋。", [])
    assert result["label"] == "insufficient_evidence"
    assert result["confidence"] <= 0.35
    assert result["cited_urls"] == []
    assert any("判定守卫" in gap for gap in result["evidence_gaps"])


async def test_cited_urls_must_come_from_evidence(monkeypatch):
    async def _fake(self, system, user, model=None):
        return {
            "label": "supported", "confidence": 0.9, "rationale": "有证据",
            "counter_argument": "", "evidence_gaps": [],
            "cited_urls": ["https://www.bbc.com/real", "https://hallucinated.example"],
        }

    monkeypatch.setattr("app.verification.judge.LLMClient.chat_json", _fake)
    result = await judge_claim("x", [{"url": "https://www.bbc.com/real", "fetch_error": None}])
    assert result["label"] == "supported"
    assert result["cited_urls"] == ["https://www.bbc.com/real"]


# --- 2026-11-29 residual faults ---

class _Fake404(Exception):
    status_code = 404


def test_model_missing_is_detected_separately_from_transient_errors():
    err = _Fake404('Error code: 404 - model_not_found: 模型不存在: sn-glm-5-3-flash')
    assert LLMClient._is_model_missing(err)
    assert not LLMClient._is_retryable(err)
    assert not LLMClient._is_model_missing(Exception("Error code: 404 - page not found"))


def test_model_fallback_candidates_are_parsed_in_order():
    from app.core.config import Settings

    s = Settings(LLM_MODEL_FALLBACKS="glm-5.4, glm-5.3-flash,glm-5.4, ,deepseek-v4-flash")
    assert s.model_fallbacks() == ["glm-5.4", "glm-5.3-flash", "deepseek-v4-flash"]


def test_retryable_transient_errors():
    # 502/503 与网关的 400 安全误拒值得重试；真正的参数错误不重试。
    assert LLMClient._is_retryable(Exception("Error code: 502 Bad Gateway"))
    assert LLMClient._is_retryable(Exception("Error code: 503 Service Unavailable"))
    assert LLMClient._is_retryable(
        Exception("Error code: 400 - Inappropriate input/output rejected for security"))
    assert not LLMClient._is_retryable(
        Exception("Error code: 400 - invalid_request: unsupported model"))


def test_definition_claim_detection_and_subject():
    assert _is_definition("水的化学式是H2O。")
    assert _is_definition("What is the capital of France?")
    assert not _is_definition("乌克兰局势最新进展")
    assert extract_subject("水的化学式是H2O。") == "水"


def test_knowledge_hit_is_trusted_and_relevant():
    from app.verification.source_policy import classify_source

    hit = {
        "title": "水 — Wikidata 结构化事实",
        "url": "https://www.wikidata.org/wiki/Q283",
        "snippet": "水（Q283）；无机化合物；化学式: H₂O",
    }
    assert classify_source(hit["url"])[0] == "authority"
    assert len(filter_relevant("水的化学式是H2O。", [hit])) == 1


async def test_knowledge_fallback_returns_authority_hits():
    # Live network available on NAS; skip gracefully offline.
    hits = await search_knowledge("水的化学式是H2O。", max_results=2)
    if not hits:  # environment without egress
        return
    assert all(h["domain"] == "wikidata.org" for h in hits)
    assert any("H₂O" in h["snippet"] or "H2O" in h["snippet"] for h in hits)


async def test_stale_model_id_falls_back_within_same_request():
    """2026-11-30: a deleted model ID must not brick the whole verifier."""
    from types import SimpleNamespace

    calls: list[str] = []

    class _Models:
        async def list(self):
            return SimpleNamespace(data=[
                SimpleNamespace(id="glm-5.4"),
                SimpleNamespace(id="glm-5.3-flash"),
            ])

    class _Completions:
        async def create(self, **kwargs):
            calls.append(kwargs["model"])
            if kwargs["model"] == "sn-glm-5-3-flash":
                raise _Fake404('Error code: 404 - model_not_found: 模型不存在: sn-glm-5-3-flash')
            return SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content='{"ok": true}'))])

    class _Client:
        models = _Models()
        chat = SimpleNamespace(completions=_Completions())

    LLMClient._resolved_models.clear()
    LLMClient._endpoint_failures.clear()
    c = LLMClient.__new__(LLMClient)
    c.model = "sn-glm-5-3-flash"
    c.judge_model = "sn-glm-5-3-flash"
    c.timeout = 5
    c.endpoints = ["https://llm.example/v1"]
    c._clients = {c.endpoints[0]: _Client()}

    result = await c.chat_json("system", "user")
    assert result == {"ok": True}
    assert calls == ["sn-glm-5-3-flash", "glm-5.4"]
    assert c.model == "glm-5.4" and c.judge_model == "glm-5.4"
    LLMClient._resolved_models.clear()
