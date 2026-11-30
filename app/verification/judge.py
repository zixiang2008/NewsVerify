from __future__ import annotations

import json
from typing import List, Dict, Any

from app.core.config import get_settings
from app.verification.llm import LLMClient

SYSTEM = """You are a fact-check judge. You receive a claim and a set of evidence items (title, url, snippet, stance hint).
You must:
- Determine label: supported / refuted / mixed / insufficient_evidence / outdated / not_checkable.
- Base verdict ONLY on provided evidence. Do not invent facts.
- "insufficient_evidence" when evidence is weak/missing; never claim supported without evidence.
- Confidence measures certainty in the LABEL, but must stay low (<=0.35) for "insufficient_evidence" and "not_checkable" — you cannot be highly certain about a claim you cannot verify. High confidence is reserved for supported/refuted with strong independent evidence.
- "outdated" when evidence shows the claim was true in the past but not now.
- Consider source independence: repeated copies of one source do not count as multiple independent evidence.
- Write strongest counter_argument before committing.
- List evidence_gaps.
Return JSON: {"label":..., "confidence":0.0-1.0, "rationale":"...", "counter_argument":"...", "evidence_gaps":["..."], "cited_urls":["..."]}."""


def _is_content_filter(message: str) -> bool:
    """上游安全过滤：智谱系常返回 400 Inappropriate input/output rejected for security reasons。"""
    m = (message or "").lower()
    return ("inappropriate input" in m or "rejected for security" in m
            or "content_filter" in m or "内容审核" in (message or ""))


async def judge_claim(claim_text: str, evidence_items: List[Dict[str, Any]]) -> Dict[str, Any]:
    llm = LLMClient()
    settings = get_settings()
    # 2026-11-29: 判定请求体瘦身。过去把每条证据的完整 600 字片段、64 位
    # content_hash、independence_chain_id、discovery 等内部字段一股脑塞进
    # prompt，6 条证据就 6500+ 字符，上游网关对大体积/内容审核偶发返回
    # 502 或 400 security-rejected。模型判定只需要 url/title/片段三要素，
    # 这里只保留必要字段并把片段压到 220 字，显著降低失败率与 token 成本。
    compact: List[Dict[str, Any]] = []
    for e in evidence_items[:12]:
        if not isinstance(e, dict):
            continue
        snippet = str(e.get("snippet") or "")[:220]
        compact.append({
            "title": str(e.get("title") or "")[:160],
            "url": str(e.get("url") or ""),
            "snippet": snippet,
            "domain": str(e.get("domain") or ""),
        })
    ev_text = json.dumps(compact, ensure_ascii=False, indent=2)
    user = f"Claim:\n{claim_text}\n\nEvidence:\n{ev_text}\n\nJudge now."
    try:
        data = await llm.chat_json(SYSTEM, user, model=settings.llm_judge_model)
    except Exception as _je:  # noqa: BLE001
        if not _is_content_filter(str(_je)):
            raise
        # 2026-11-29 顺风补丁：上游对战争/灾难类正文会返回 400
        # "Inappropriate input/output rejected for security reasons"。先把片段再压到
        # 80 字重试一次；仍被拒就把该条判为"需人工复核"，避免整条核查报废、
        # 连带同一事务里已持久化的证据一起回滚丢失。
        _slim = []
        for _c in compact:
            _x = dict(_c)
            _x["snippet"] = str(_x.get("snippet") or "")[:80]
            _slim.append(_x)
        _user2 = ("Claim:\n" + claim_text + "\n\nEvidence:\n"
                  + json.dumps(_slim, ensure_ascii=False, indent=2) + "\n\nJudge now.")
        try:
            data = await llm.chat_json(SYSTEM, _user2, model=settings.llm_judge_model)
        except Exception as _je2:  # noqa: BLE001
            if not _is_content_filter(str(_je2)):
                raise
            return {
                "label": "insufficient_evidence",
                "confidence": 0.2,
                "rationale": "判定模型以安全策略拒绝处理该内容（内容过滤），本次未给出结论，需人工复核。",
                "counter_argument": "",
                "evidence_gaps": ["内容过滤: " + str(_je2)[:200]],
                "cited_urls": [],
            }
    if not isinstance(data, dict) or data.get("_parse_error") or not data.get("label"):
        # 2026-11-29 顺风补丁：模型偶尔返回空内容或非 JSON（实测出现 confidence 0、
        # rationale 空、label 缺省的"假 insufficient_evidence"）。这属于模型没答上来，
        # 不能当成"证据不足"记库：先重试一次，仍无效才降级并写明原因。
        try:
            data = await llm.chat_json(SYSTEM, user, model=settings.llm_judge_model)
        except Exception as _je3:  # noqa: BLE001
            data = {"_parse_error": True, "_raw": str(_je3)[:200]}
        if not isinstance(data, dict) or data.get("_parse_error") or not data.get("label"):
            return {
                "label": "insufficient_evidence",
                "confidence": 0.2,
                "rationale": "判定模型本次未返回可解析的结论（空内容或非法 JSON），已自动降级，需人工复核。",
                "counter_argument": "",
                "evidence_gaps": ["模型空返回: " + str(data)[:200]],
                "cited_urls": [],
            }

    label = data.get("label", "insufficient_evidence")
    if label not in {"supported", "refuted", "mixed", "insufficient_evidence", "outdated", "not_checkable"}:
        label = "insufficient_evidence"
    confidence = float(data.get("confidence", 0.0) or 0.0)
    confidence = max(0.0, min(1.0, confidence))
    # An "insufficient evidence" verdict is by definition low-certainty: the
    # model cannot be 1.0 sure about a claim it just said it cannot verify.
    # Cap it so the UI/API never surfaces the contradictory
    # insufficient_evidence + confidence 1.0 combination seen on 2026-11-21.
    if label == "insufficient_evidence":
        confidence = min(confidence, 0.35)
    elif label == "not_checkable":
        confidence = min(confidence, 0.5)

    # 2026-11-24 判定守卫：supported / refuted / mixed / outdated 必须至少有
    # 一条可打开的来源 URL。历史数据里曾出现"已核实但证据为空"的记录；模型
    # 也可能在证据被拦截页污染后给出高置信结论。这里在写库前强制降级。
    openable = [
        str(e.get("url", ""))
        for e in evidence_items
        if isinstance(e, dict)
        and str(e.get("url", "")).startswith(("http://", "https://"))
        and not e.get("fetch_error")
    ]
    verdict_labels = {"supported", "refuted", "mixed", "outdated"}
    gaps = list(data.get("evidence_gaps", []) or [])
    if label in verdict_labels and not openable:
        gaps.append("判定守卫：没有可打开的证据 URL，结论自动降级为 insufficient_evidence")
        return {
            "label": "insufficient_evidence",
            "confidence": min(confidence, 0.35),
            "rationale": (data.get("rationale", "") or "") +
                         " [判定守卫：原结论缺少可打开来源，已降级]",
            "counter_argument": data.get("counter_argument", ""),
            "evidence_gaps": gaps,
            "cited_urls": [],
        }
    # 引用的 URL 必须来自本次证据池，杜绝"引用了不存在的来源"。
    allowed = set(openable)
    cited = [u for u in (data.get("cited_urls", []) or []) if u in allowed] if openable else []
    return {
        "label": label,
        "confidence": confidence,
        "rationale": data.get("rationale", ""),
        "counter_argument": data.get("counter_argument", ""),
        "evidence_gaps": gaps,
        "cited_urls": cited,
    }