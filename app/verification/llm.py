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
    # 配置里的模型 ID 被上游删除时，解析出的可用替代模型（进程内缓存）。
    _resolved_models: Dict[str, str] = {}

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

    @staticmethod
    def _is_model_missing(e: Exception) -> bool:
        """判断是否是「配置里的模型 ID 已失效」，这类错误重试同一个 ID 没有意义。

        2026-11-30 故障：上游把 sn-glm-5-3-flash 从 /v1/models 删除，主备端点
        都稳定返回 404 model_not_found；旧逻辑把它当普通参数错误，直接整单报废。
        """
        status = getattr(e, "status_code", None)
        if status not in (None, 400, 404):
            return False
        text = str(e).lower()
        return any(k in text for k in (
            "model_not_found", "model not found", "模型不存在",
            "unknown model", "does not exist", "invalid model",
            "unsupported model",
        ))

    async def _resolve_model(self, failed_model: str) -> Optional[str]:
        """从各端点 /v1/models 选一个当前可用的替代模型。"""
        cached = LLMClient._resolved_models.get(failed_model)
        if cached:
            return cached
        import asyncio

        settings = get_settings()
        preferred = [m for m in settings.model_fallbacks() if m != failed_model]
        seen: List[str] = []
        for url in self._ordered_endpoints():
            try:
                listing = await asyncio.wait_for(self._clients[url].models.list(), timeout=8)
                ids = [str(getattr(m, "id", "")) for m in listing.data if getattr(m, "id", "")]
            except Exception:  # noqa: BLE001 - 该端点不可用就换下一个
                continue
            seen.extend(i for i in ids if i not in seen)
            for candidate in preferred + ids:
                if candidate and candidate != failed_model and candidate in ids:
                    LLMClient._resolved_models[failed_model] = candidate
                    return candidate
        # 端点目录都拿不到时，也不盲目换未验证的 ID（避免把 404 变成另一种 404）。
        return None

    async def _chat(self, system: str, user: str, model: str, temperature: float,
                    json_mode: bool) -> tuple[str, str, float, str]:
        """依次尝试各端点（端点内按 LLM_MAX_RETRIES 重试）。

        返回 (content, used_endpoint, elapsed_seconds, used_model)。
        2026-11-29：LLM_MAX_RETRIES 真正生效，瞬态 5xx / 内容审核误拒重试。
        2026-11-30：配置模型 ID 被上游删除时，实时查 /v1/models 选替代模型并
        在同一请求内重试，避免一个过期 ID 让整个核查功能停摆 12 小时。
        """
        import asyncio
        import time

        tries = max(1, int(getattr(get_settings(), "llm_max_retries", 1) or 1))
        errors: List[str] = []
        candidates = [model]
        cached = LLMClient._resolved_models.get(model)
        if cached and cached != model:
            candidates.append(cached)
        resolved = False

        for candidate in candidates:
            for url in self._ordered_endpoints():
                client = self._clients[url]
                _tries = tries if LLMClient._endpoint_failures.get(url, 0) == 0 else 1
                for attempt in range(1, _tries + 1):
                    started = time.perf_counter()
                    try:
                        kwargs: Dict[str, Any] = {
                            "model": candidate,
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
                        return content, url, elapsed, candidate
                    except Exception as e:  # noqa: BLE001 - 端点级统一容错
                        self._mark_failure(url)
                        errors.append(f"{url}/{candidate} try{attempt}: {type(e).__name__}: {str(e)[:160]}")
                        if self._is_model_missing(e) and not resolved:
                            resolved = True
                            alt = await self._resolve_model(model)
                            if alt and alt not in candidates:
                                candidates.append(alt)
                            break  # 换模型重试，不再用同一个失效 ID 打其它端点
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
        content, _url, _elapsed, used = await self._chat(system, user, m, temperature, True)
        if used != m:
            # 后续调用直接用已验证的 ID，避免每次都先吃一个 404。
            if m == self.model:
                self.model = used
            if m == self.judge_model:
                self.judge_model = used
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
        content, _url, _elapsed, used = await self._chat(system, user, m, temperature, False)
        if used != m:
            if m == self.model:
                self.model = used
            if m == self.judge_model:
                self.judge_model = used
        return content
