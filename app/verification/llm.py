from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from openai import AsyncOpenAI

from app.core.config import get_settings


class LLMClient:
    """OpenAI 兼容客户端，支持主/备 API 自动切换。

    - 主 API (LLM_BASE_URL) 不可用时自动切到备用 (LLM_BASE_URL_FALLBACK)。
    - 端点级熔断：某端点连续失败后在本进程内暂时跳过，避免每次都等待超时。
    - 记录最近一次实际使用的端点与延迟，供系统状态面板展示。
    """

    # 类级熔断状态，进程内共享
    _endpoint_failures: Dict[str, int] = {}
    _MAX_ENDPOINT_FAILURES = 2

    def __init__(self) -> None:
        s = get_settings()
        self.model = s.llm_model
        self.judge_model = s.llm_judge_model
        self.timeout = s.llm_timeout_seconds
        self.api_key = s.llm_api_key or "sk-noop"
        self.endpoints: List[str] = s.llm_endpoints()
        self._clients: Dict[str, AsyncOpenAI] = {}
        for url in self.endpoints:
            # max_retries=0：重试由本类的主备切换统一负责，避免 openai 内部
            # 再叠加 N 次 60s 超时导致单个任务卡几分钟。
            self._clients[url] = AsyncOpenAI(
                base_url=url, api_key=self.api_key, timeout=self.timeout, max_retries=0
            )

    def _ordered_endpoints(self) -> List[str]:
        """把熔断中的端点排到后面。"""
        return sorted(
            self.endpoints,
            key=lambda u: LLMClient._endpoint_failures.get(u, 0),
        )

    def _mark_failure(self, url: str) -> None:
        LLMClient._endpoint_failures[url] = LLMClient._endpoint_failures.get(url, 0) + 1

    def _mark_success(self, url: str) -> None:
        LLMClient._endpoint_failures[url] = 0

    @classmethod
    def last_used_endpoint(cls) -> str:
        s = get_settings()
        eps = s.llm_endpoints()
        if not eps:
            return ""
        return min(eps, key=lambda u: cls._endpoint_failures.get(u, 0))

    @classmethod
    def endpoint_health(cls) -> Dict[str, int]:
        return {u: cls._endpoint_failures.get(u, 0) for u in get_settings().llm_endpoints()}

    async def _chat(self, system: str, user: str, model: str, temperature: float,
                    json_mode: bool) -> tuple[str, str, float]:
        """依次尝试各端点（端点内按 LLM_MAX_RETRIES 重试），返回 (content, used_endpoint, elapsed_seconds)。

        2026-11-29 修复：原先写死 max_retries=0、每个端点只试一次，.env 里的
        LLM_MAX_RETRIES 从未生效；判定阶段偶发 502 就整单报废，且报错只保留
        最后一个端点的错误，看不出主端点为什么失败。
        """
        import asyncio
        import time

        tries = max(1, int(getattr(get_settings(), "llm_max_retries", 1) or 1))
        errors: List[str] = []
        for url in self._ordered_endpoints():
            client = self._clients[url]
            _tries = tries if LLMClient._endpoint_failures.get(url, 0) == 0 else 1
            for attempt in range(1, _tries + 1):
                started = time.perf_counter()
                try:
                    kwargs: Dict[str, Any] = {
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        "temperature": temperature,
                    }
                    if json_mode:
                        kwargs["response_format"] = {"type": "json_object"}
                    resp = await client.chat.completions.create(**kwargs)
                    content = resp.choices[0].message.content or ""
                    elapsed = time.perf_counter() - started
                    self._mark_success(url)
                    return content, url, elapsed
                except Exception as e:  # noqa: BLE001 - 端点级统一容错
                    self._mark_failure(url)
                    errors.append(f"{url} try{attempt}: {type(e).__name__}: {str(e)[:160]}")
                    if not self._is_retryable(e):
                        break
                    if attempt < _tries:
                        await asyncio.sleep(0.5 * attempt)
        raise RuntimeError("all LLM endpoints failed: " + " | ".join(errors[-6:]))

    @staticmethod
    def _is_retryable(e: Exception) -> bool:
        """瞬态错误才重试。

        2026-11-29: 除 5xx / 408 / 429 / 连接超时外，还要覆盖网关的
        ``400 Inappropriate input/output rejected for security`` —— 这是上游
        内容审核的间歇性误拒（同一批证据隔几秒重试常能通过），当时正因被判
        不可重试，俄乌题在证据持久化后 attempts=1 直接整单报废。真正参数错误
        （invalid_request / bad request / unsupported model）仍不重试。
        """
        status = getattr(e, "status_code", None)
        text = str(e).lower()
        if isinstance(status, int):
            if status >= 500 or status in (408, 409, 429):
                return True
            if status == 400 and any(
                k in text for k in ("inappropriate", "rejected for security",
                                    "inappropriate input", "content filter", "moderation")
            ):
                return True
            return False
        return any(k in text for k in (
            "timeout", "timed out", "502", "503", "504",
            "connection", "reset", "temporarily", "inappropriate input",
            "rejected for security",
        ))

    async def chat_json(self, system: str, user: str, model: Optional[str] = None,
                        temperature: float = 0.2) -> Dict[str, Any]:
        m = model or self.model
        content, _url, _elapsed = await self._chat(system, user, m, temperature, True)
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # 尝试从文本中提取 JSON
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1:
                try:
                    return json.loads(content[start:end + 1])
                except Exception:
                    pass
            return {"_raw": content, "_parse_error": True}

    async def chat_text(self, system: str, user: str, model: Optional[str] = None,
                        temperature: float = 0.3) -> str:
        m = model or self.model
        content, _url, _elapsed = await self._chat(system, user, m, temperature, False)
        return content
