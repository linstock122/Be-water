# -*- coding: utf-8 -*-
"""百度文心一言服务封装"""
import json
import logging
import requests
from typing import Optional
from app.services.base import BaseService
from app.services.circuit_breaker import CircuitBreaker
from config.settings import settings

logger = logging.getLogger("qianfan_service")


class QianfanService(BaseService):
    """百度文心一言大语言模型服务"""

    def __init__(self):
        super().__init__(service_name="Qianfan")
        self._cb = CircuitBreaker(name="Qianfan", failure_threshold=3, recovery_timeout=60.0)
        self._api_key = settings.qianfan_api_key
        self._secret_key = settings.qianfan_secret_key
        self._access_token = None
        self._token_expire_time = 0

    def _get_access_token(self) -> Optional[str]:
        """获取百度文心 OAuth access_token"""
        import time
        if not self._api_key or not self._secret_key:
            return None

        if self._access_token and time.time() < self._token_expire_time:
            return self._access_token

        try:
            url = "https://aip.baidubce.com/oauth/2.0/token"
            params = {
                "grant_type": "client_credentials",
                "client_id": self._api_key,
                "client_secret": self._secret_key,
            }
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            self._access_token = data.get("access_token")
            self._token_expire_time = time.time() + (data.get("expires_in", 2592000) - 300)
            logger.info("Qianfan access token obtained")
            return self._access_token
        except Exception as e:
            logger.error("Failed to get Qianfan access token: %s", e)
            return None

    def call(self, prompt: str, temperature: float = 0.3,
             top_p: float = 0.85, max_tokens: int = 2048,
             history: Optional[list] = None,
             system_prompt: Optional[str] = None) -> str:
        """调用百度文心一言 API"""
        return self._cb.call(
            self._do_generate, prompt, temperature,
            top_p, max_tokens, history, system_prompt
        )

    def _do_generate(self, prompt: str, temperature: float,
                     top_p: float, max_tokens: int,
                     history: Optional[list],
                     system_prompt: Optional[str]) -> str:
        token = self._get_access_token()
        if not token:
            logger.warning("Qianfan credentials not configured")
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
            "messages": messages,
            "temperature": temperature,
            "top_p": top_p,
            "max_tokens": max_tokens,
        }

        try:
            resp = requests.post(
                "https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/completions",
                headers={"Content-Type": "application/json"},
                params={"access_token": token},
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("result"):
                return data["result"]
            elif data.get("error_code"):
                logger.error("Qianfan API error: %s - %s",
                            data.get("error_code"), data.get("error_msg"))
                return self._fallback_response(prompt)
            return self._fallback_response(prompt)
        except requests.exceptions.Timeout:
            logger.error("Qianfan API timeout")
            return self._fallback_response(prompt)
        except Exception as e:
            logger.error("Qianfan API error: %s", e)
            return self._fallback_response(prompt)

    def _fallback_response(self, prompt: str) -> str:
        return (
            "当前未配置百度文心 API Key，以下是基于水利领域知识的回答：\n"
            "水利工程的主要类型包括防洪工程、灌溉工程、水力发电工程、航运工程等。"
            "如需获取基于文心大模型的精确回答，请配置 Qianfan API Key。"
        )

    def health_check(self) -> bool:
        if not self._api_key or not self._secret_key:
            return True
        token = self._get_access_token()
        return token is not None