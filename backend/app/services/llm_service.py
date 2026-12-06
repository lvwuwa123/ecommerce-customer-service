"""大语言模型服务 - 智谱 GLM（OpenAI 兼容接口）。

文档原文使用 httpx 直接 POST /chat/completions，本实现保留该方式，
并补齐：重试、超时、JSON 容错解析、工具调用（Function Calling）。
"""
import asyncio
import json
import re
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

from app.core.config import settings
from app.utils.logger import logger


class LLMService:
    """智谱 GLM 服务，兼容 OpenAI Chat Completions 协议。"""

    def __init__(self):
        self.api_key = settings.llm_api_key
        self.model = settings.LLM_MODEL
        self.api_base = settings.LLM_API_BASE.rstrip("/")
        self.max_tokens = settings.LLM_MAX_TOKENS
        self.temperature = settings.LLM_TEMPERATURE
        self.timeout = settings.LLM_TIMEOUT

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _url(self) -> str:
        return f"{self.api_base}/chat/completions"

    @staticmethod
    def _extract_content(payload: Dict[str, Any]) -> str:
        try:
            return payload["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            return ""

    async def generate(
        self,
        prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        retries: int = 2,
    ) -> str:
        """单轮文本生成。"""
        if not settings.llm_configured:
            return "抱歉，模型服务尚未配置，请联系管理员。"

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }

        last_error: Optional[Exception] = None
        for attempt in range(retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        self._url(), headers=self._headers(), json=payload
                    )
                    response.raise_for_status()
                    content = self._extract_content(response.json())
                    if content:
                        return content
                    logger.warning(f"LLM 返回空内容，响应: {response.text[:200]}")
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                logger.warning(f"LLM 生成失败（第 {attempt + 1} 次）: {exc}")
                if attempt < retries:
                    await asyncio.sleep(0.5 * (attempt + 1))

        logger.error(f"LLM 生成最终失败: {last_error}")
        return "抱歉，服务暂时不可用，请稍后重试。"

    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        retries: int = 2,
    ) -> Dict[str, Any]:
        """多轮对话；返回 {"content": str, "tool_calls": [...]}。"""
        if not settings.llm_configured:
            return {
                "content": "抱歉，模型服务尚未配置，请联系管理员。",
                "tool_calls": [],
            }

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": self.max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        last_error: Optional[Exception] = None
        for attempt in range(retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        self._url(), headers=self._headers(), json=payload
                    )
                    response.raise_for_status()
                    data = response.json()
                    message = data["choices"][0]["message"]
                    return {
                        "content": message.get("content") or "",
                        "tool_calls": message.get("tool_calls") or [],
                    }
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                logger.warning(f"LLM 对话失败（第 {attempt + 1} 次）: {exc}")
                if attempt < retries:
                    await asyncio.sleep(0.5 * (attempt + 1))

        logger.error(f"LLM 对话最终失败: {last_error}")
        return {"content": "抱歉，服务暂时不可用，请稍后重试。", "tool_calls": []}

    async def chat_text(self, messages: List[Dict[str, str]]) -> str:
        """多轮对话，只要文本。"""
        result = await self.chat(messages)
        return result["content"]

    async def stream(self, messages: List[Dict[str, str]]) -> AsyncIterator[str]:
        """流式输出（SSE）。"""
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": True,
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST", self._url(), headers=self._headers(), json=payload
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        chunk = line[6:].strip()
                        if chunk == "[DONE]":
                            break
                        try:
                            data = json.loads(chunk)
                            delta = data["choices"][0].get("delta", {})
                            text = delta.get("content", "")
                            if text:
                                yield text
                        except (json.JSONDecodeError, KeyError, IndexError):
                            continue
        except Exception as exc:  # noqa: BLE001
            logger.error(f"LLM 流式输出失败: {exc}")
            yield "抱歉，服务暂时不可用。"

    async def generate_json(self, prompt: str) -> Optional[Dict[str, Any]]:
        """生成并解析 JSON，兼容模型偶尔返回 markdown 代码块的情况。"""
        raw = await self.generate(prompt, temperature=0.1)
        if not raw:
            return None
        cleaned = raw.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            match = re.search(r"\{[\s\S]*\}", cleaned)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    pass
            logger.warning(f"JSON 解析失败: {raw[:200]}")
            return None
