# -*- coding: utf-8 -*-
"""Flask App Factory"""
import logging
import os
from pathlib import Path
from flask import Flask, send_file

# 配置全局日志，确保 ASR/TTS/LLM 的诊断日志可见
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)

# 全局故障切换管理器
_failover_manager = None


def get_failover_manager():
    """获取故障切换管理器"""
    return _failover_manager


def create_app(config_name: str = "default") -> Flask:
    global _failover_manager
    
    app = Flask(__name__, static_folder="app/static")
    app.config["SECRET_KEY"] = os.environ.get("WCA_SECRET_KEY", "dev-key")
    app.config["JSON_AS_ASCII"] = False  # 支持中文

    # 初始化多模型故障切换管理器
    from app.core.failover_manager import FailoverManager
    _failover_manager = FailoverManager()
    
    # 注册主模型：DeepSeek
    from app.services.llm_service import LLMService
    deepseek_service = LLMService()
    _failover_manager.register_service("deepseek", deepseek_service, priority=1)
    
    # 注册备用模型：百度文心
    from app.services.qianfan_service import QianfanService
    qianfan_service = QianfanService()
    _failover_manager.register_service("qianfan", qianfan_service, priority=2)
    
    # 注册备用模型：阿里通义
    from app.services.dashscope_service import DashScopeService
    dashscope_service = DashScopeService()
    _failover_manager.register_service("dashscope", dashscope_service, priority=3)
    
    # 启动健康检查线程
    _failover_manager.start()
    logging.info("Multi-model failover system initialized")

    # 注册蓝图
    from app.api.v1 import api_bp
    app.register_blueprint(api_bp, url_prefix="/api/v1")

    # 初始化模型管理 API
    from app.api.v1.model import init_failover_manager
    init_failover_manager(_failover_manager)

    # 注册错误处理
    from app.api.errors import register_error_handlers
    register_error_handlers(app)

    # 首页
    @app.route("/")
    def index():
        static_dir = Path(__file__).parent / "static"
        html_path = static_dir / "index.html"
        if html_path.exists():
            return send_file(str(html_path))
        return {"service": "water-conservancy-assistant", "version": "2.0.0", "docs": "/api/v1/health"}

    # 应用关闭时停止故障切换管理器
    @app.teardown_appcontext
    def shutdown_failover_manager(exception=None):
        if _failover_manager:
            _failover_manager.stop()

    return app
