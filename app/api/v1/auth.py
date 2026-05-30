# -*- coding: utf-8 -*-
"""用户认证 API"""
from flask import jsonify, request
from app.api.v1 import api_bp
from app.midware.auth import create_token, require_auth


@api_bp.route("/auth/login", methods=["POST"])
def login():
    """用户登录获取 JWT 令牌"""
    data = request.get_json(silent=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()
    
    if not username or not password:
        return jsonify({
            "error_code": "P001",
            "message": "请提供用户名和密码"
        }), 400
    
    # 验证用户（实际项目中应从数据库验证）
    if username == "admin" and password == "admin123":
        token = create_token(username, role="admin")
        return jsonify({
            "status": "success",
            "token": token,
            "user_id": username,
            "role": "admin"
        })
    elif username == "user" and password == "user123":
        token = create_token(username, role="user")
        return jsonify({
            "status": "success",
            "token": token,
            "user_id": username,
            "role": "user"
        })
    
    return jsonify({
        "error_code": "S003",
        "message": "用户名或密码错误"
    }), 401


@api_bp.route("/auth/validate", methods=["GET"])
@require_auth()
def validate_token():
    """验证 JWT 令牌"""
    user = getattr(request, "user", None)
    if user:
        return jsonify({
            "status": "success",
            "user_id": user.get("user_id"),
            "role": user.get("role")
        })
    return jsonify({
        "error_code": "S003",
        "message": "令牌无效"
    }), 401