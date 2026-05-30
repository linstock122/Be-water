# -*- coding: utf-8 -*-
"""多模型故障切换管理器（报告第9章）"""
import logging
import threading
import time
from typing import Optional, List, Dict, Callable

logger = logging.getLogger("failover_manager")


class LLMServiceWrapper:
    """LLM服务包装器"""
    def __init__(self, name: str, service: object, priority: int):
        self.name = name
        self.service = service
        self.priority = priority
        self.healthy = True
        self.consecutive_failures = 0
        self.last_checked = 0


class FailoverManager:
    """多模型故障切换管理器：主模型失败时自动切换到备用模型"""

    def __init__(self):
        self._services: List[LLMServiceWrapper] = []
        self._current_service: Optional[LLMServiceWrapper] = None
        self._lock = threading.Lock()
        self._health_check_interval = 30
        self._max_failures = 3
        self._health_thread = None
        self._running = False

    def register_service(self, name: str, service: object, priority: int = 10):
        """注册LLM服务（priority越小优先级越高）"""
        wrapper = LLMServiceWrapper(name, service, priority)
        self._services.append(wrapper)
        self._services.sort(key=lambda x: x.priority)
        if not self._current_service:
            self._current_service = self._services[0]
        logger.info("Registered LLM service: %s (priority=%d)", name, priority)

    def _check_health(self, wrapper: LLMServiceWrapper) -> bool:
        """检查单个服务健康状态"""
        try:
            result = wrapper.service.health_check()
            if result:
                wrapper.consecutive_failures = 0
                wrapper.healthy = True
            else:
                wrapper.consecutive_failures += 1
                wrapper.healthy = False
            wrapper.last_checked = time.time()
            return result
        except Exception as e:
            logger.error("Health check failed for %s: %s", wrapper.name, e)
            wrapper.consecutive_failures += 1
            wrapper.healthy = False
            return False

    def _health_check_loop(self):
        """后台健康检查循环"""
        while self._running:
            with self._lock:
                for wrapper in self._services:
                    self._check_health(wrapper)
                
                # 检查当前服务是否健康，如果不健康则切换
                if self._current_service and not self._current_service.healthy:
                    self._failover()
            
            time.sleep(self._health_check_interval)

    def _failover(self):
        """执行故障切换"""
        logger.warning("Current service %s is unhealthy, initiating failover",
                       self._current_service.name if self._current_service else "None")
        
        # 找到下一个健康的服务
        for wrapper in self._services:
            if wrapper != self._current_service and wrapper.healthy:
                old_name = self._current_service.name if self._current_service else "None"
                self._current_service = wrapper
                logger.info("Failover complete: %s -> %s", old_name, wrapper.name)
                return
        
        # 如果没有健康服务，选择失败次数最少的
        if self._services:
            self._services.sort(key=lambda x: x.consecutive_failures)
            self._current_service = self._services[0]
            logger.warning("No healthy service found, using least failed: %s",
                          self._current_service.name)

    def call(self, prompt: str, temperature: float = 0.3,
             top_p: float = 0.85, max_tokens: int = 2048,
             history: Optional[List[Dict]] = None,
             system_prompt: Optional[str] = None) -> str:
        """调用LLM服务（带故障切换）"""
        if not self._services:
            raise ValueError("No LLM service registered")

        attempts = 0
        max_attempts = len(self._services)
        
        while attempts < max_attempts:
            with self._lock:
                current = self._current_service
            
            if not current:
                raise ValueError("No available LLM service")
            
            try:
                result = current.service.call(
                    prompt, temperature, top_p, max_tokens, history, system_prompt
                )
                # 调用成功，重置失败计数
                with self._lock:
                    current.consecutive_failures = 0
                    current.healthy = True
                return result
            except Exception as e:
                logger.error("LLM call failed on %s: %s", current.name, e)
                attempts += 1
                
                with self._lock:
                    current.consecutive_failures += 1
                    current.healthy = False
                    
                    if current.consecutive_failures >= self._max_failures:
                        logger.warning("Service %s exceeded max failures (%d), marking unhealthy",
                                      current.name, self._max_failures)
                        self._failover()
        
        raise RuntimeError("All LLM services failed")

    def get_current_service(self) -> Optional[str]:
        """获取当前使用的服务名称"""
        with self._lock:
            return self._current_service.name if self._current_service else None

    def get_service_status(self) -> List[Dict]:
        """获取所有服务状态"""
        with self._lock:
            return [{
                "name": s.name,
                "healthy": s.healthy,
                "consecutive_failures": s.consecutive_failures,
                "priority": s.priority,
                "last_checked": s.last_checked,
                "is_current": s == self._current_service,
            } for s in self._services]

    def switch_service(self, name: str) -> bool:
        """手动切换到指定服务"""
        with self._lock:
            for wrapper in self._services:
                if wrapper.name == name:
                    old_name = self._current_service.name if self._current_service else "None"
                    self._current_service = wrapper
                    logger.info("Manual switch: %s -> %s", old_name, name)
                    return True
        return False

    def start(self):
        """启动健康检查线程"""
        if not self._running:
            self._running = True
            self._health_thread = threading.Thread(target=self._health_check_loop, daemon=True)
            self._health_thread.start()
            logger.info("FailoverManager started")

    def stop(self):
        """停止健康检查线程"""
        self._running = False
        if self._health_thread:
            self._health_thread.join(timeout=5)
        logger.info("FailoverManager stopped")

    def health_check(self) -> bool:
        """检查管理器整体健康状态"""
        with self._lock:
            if not self._current_service:
                return False
            return self._check_health(self._current_service)