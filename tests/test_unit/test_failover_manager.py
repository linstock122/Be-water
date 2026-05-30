# -*- coding: utf-8 -*-
"""FailoverManager 故障切换管理器测试"""
import pytest
import time
from unittest.mock import Mock, patch


class MockLLMService:
    def __init__(self, name: str, healthy: bool = True, call_delay: float = 0):
        self.name = name
        self._healthy = healthy
        self._call_delay = call_delay
        self.call_count = 0

    def health_check(self) -> bool:
        return self._healthy

    def call(self, prompt: str, **kwargs) -> str:
        self.call_count += 1
        if self._call_delay:
            time.sleep(self._call_delay)
        if not self._healthy:
            raise Exception(f"{self.name} service unavailable")
        return f"Response from {self.name}"


class TestFailoverManager:
    def test_register_service(self):
        from app.core.failover_manager import FailoverManager

        fm = FailoverManager()
        mock_svc = MockLLMService("test")
        fm.register_service("test", mock_svc, priority=1)

        assert fm.get_current_service() == "test"
        status = fm.get_service_status()
        assert len(status) == 1
        assert status[0]["name"] == "test"
        assert status[0]["priority"] == 1

    def test_multiple_services_priority(self):
        from app.core.failover_manager import FailoverManager

        fm = FailoverManager()
        fm.register_service("low", MockLLMService("low"), priority=3)
        fm.register_service("high", MockLLMService("high"), priority=1)
        fm.register_service("medium", MockLLMService("medium"), priority=2)

        assert fm.get_current_service() == "high"

    def test_manual_switch(self):
        from app.core.failover_manager import FailoverManager

        fm = FailoverManager()
        fm.register_service("svc1", MockLLMService("svc1"), priority=1)
        fm.register_service("svc2", MockLLMService("svc2"), priority=2)

        assert fm.get_current_service() == "svc1"
        success = fm.switch_service("svc2")
        assert success
        assert fm.get_current_service() == "svc2"

    def test_manual_switch_invalid(self):
        from app.core.failover_manager import FailoverManager

        fm = FailoverManager()
        fm.register_service("svc1", MockLLMService("svc1"), priority=1)

        success = fm.switch_service("nonexistent")
        assert not success

    def test_failover_on_failure(self):
        from app.core.failover_manager import FailoverManager

        fm = FailoverManager()
        fm._max_failures = 2

        healthy_svc = MockLLMService("healthy", healthy=True)
        unhealthy_svc = MockLLMService("unhealthy", healthy=False)

        fm.register_service("primary", healthy_svc, priority=1)
        fm.register_service("backup", unhealthy_svc, priority=2)

        assert fm.get_current_service() == "primary"

    def test_get_service_status(self):
        from app.core.failover_manager import FailoverManager

        fm = FailoverManager()
        fm.register_service("svc1", MockLLMService("svc1", healthy=True), priority=1)
        fm.register_service("svc2", MockLLMService("svc2", healthy=False), priority=2)

        status = fm.get_service_status()
        assert len(status) == 2

        svc1_status = next(s for s in status if s["name"] == "svc1")
        assert svc1_status["healthy"] is True
        assert svc1_status["is_current"] is True

    def test_health_check_method(self):
        from app.core.failover_manager import FailoverManager

        fm = FailoverManager()
        mock_svc = MockLLMService("test", healthy=True)
        fm.register_service("test", mock_svc, priority=1)

        assert fm.health_check() is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
