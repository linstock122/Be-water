# -*- coding: utf-8 -*-
"""模型管理 API"""
from flask import jsonify, request
from app.api.v1 import api_bp

_failover_manager = None


def init_failover_manager(manager):
    global _failover_manager
    _failover_manager = manager


@api_bp.route("/model/switch", methods=["PUT"])
def model_switch():
    """手动切换 LLM 模型"""
    if not _failover_manager:
        return jsonify({
            "error_code": "SYSTEM001",
            "message": "FailoverManager not initialized"
        }), 500

    data = request.get_json(silent=True) or {}
    model_name = data.get("model_name", "").strip()

    if not model_name:
        return jsonify({
            "error_code": "P001",
            "message": "请提供模型名称"
        }), 400

    success = _failover_manager.switch_service(model_name)
    if success:
        return jsonify({
            "status": "success",
            "message": f"已切换到 {model_name}",
            "current_model": _failover_manager.get_current_service()
        })
    else:
        return jsonify({
            "error_code": "P002",
            "message": f"未找到模型: {model_name}"
        }), 404