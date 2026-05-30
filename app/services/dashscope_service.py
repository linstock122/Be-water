# -*- coding: utf-8 -*-
"""阿里通义千问服务封装"""
import logging
import requests
from typing import Optional
from app.services.base import BaseService
from app.services.circuit_breaker import CircuitBreaker
from config.settings import settings

logger = logging.getLogger("dashscope_service")


class DashScopeService(BaseService):
    """阿里通义千问大语言模型服务"""

    def __init__(self):
        super().__init__(service_name="DashScope")
        self._cb = CircuitBreaker(name="DashScope", failure_threshold=3, recovery_timeout=60.0)
        self._api_key = settings.dashscope_api_key
        self._model = settings.dashscope_model or "qwen-turbo"

    @property
    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def call(self, prompt: str, temperature: float = 0.3,
             top_p: float = 0.85, max_tokens: int = 2048,
             history: Optional[list] = None,
             system_prompt: Optional[str] = None) -> str:
        """调用阿里通义千问 API"""
        return self._cb.call(
            self._do_generate, prompt, temperature,
            top_p, max_tokens, history, system_prompt
        )

    def _do_generate(self, prompt: str, temperature: float,
                     top_p: float, max_tokens: int,
                     history: Optional[list],
                     system_prompt: Optional[str]) -> str:
        if not self._api_key:
            logger.warning("DashScope API key not configured")
            return self._fallback_response(prompt)

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        else:
            messages.append({
                "role": "system",
                "content": (
                    "你是水利工程技术领域的专业助手。请基于以下原则回答："
                    "1) 优先引用水利行业规范（SL标准）作为依据；"
                    "2) 涉及计算时展示完整推导过程；"
                    "3) 使用专业术语，必要时附解释；"
                    "4) 不确定的内容请明确说明。"
                ),
            })

        if history:
            for h in history[-10:]:
                role = h.get("role", "user")
                content = h.get("content", "")
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self._model,
            "input": {"messages": messages},
            "parameters": {
                "temperature": temperature,
                "top_p": top_p,
                "max_tokens": max_tokens,
            },
        }

        try:
            resp = requests.post(
                "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation",
                headers=self._headers,
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            output = data.get("output", {})
            choices = output.get("choices", [])
            if choices:
                return choices[0].get("message", {}).get("content", "")
            return self._fallback_response(prompt)
        except requests.exceptions.Timeout:
            logger.error("DashScope API timeout")
            return self._fallback_response(prompt)
        except Exception as e:
            logger.error("DashScope API error: %s", e)
            return self._fallback_response(prompt)

    def _fallback_response(self, prompt: str) -> str:
        return (
            "当前未配置阿里通义 API Key，以下是基于水利领域知识的回答：\n"
            "水利工程的主要类型包括防洪工程、灌溉工程、水力发电工程、航运工程等。"
            "如需获取基于通义大模型的精确回答，请配置 DashScope API Key。"
        )

    def health_check(self) -> bool:
        if not self._api_key:
            return True
        try:
            resp = requests.get(
                "https://dashscope.aliyuncs.com/api/v1/models",
                headers=self._headers,
                timeout=5,
            )
            return resp.status_code == 200
        except Exception:
            return False