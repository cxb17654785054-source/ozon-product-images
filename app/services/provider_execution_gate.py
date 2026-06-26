# -*- coding: utf-8 -*-
"""Provider Execution Gate - 外部服务商执行安全闸

此模块实现 Task 5 图片处理管线的全局安全闸机制。

核心设计:
- 默认禁止所有付费外部 API 调用
- 只有显式授权参数才能启用真实执行
- 不读取 .env、token、cookie、secret 敏感配置
- 本地能力（OCR、OpenCV、Pillow）默认可用但也可关闭

授权方式:
- 代码参数: real_provider_execution_allowed=True
- CLI 参数: --real-provider-execution
- 禁止通过 .env 自动放行

阻断状态:
- BLOCKED_REAL_PROVIDER_EXECUTION_NOT_AUTHORIZED
"""
from __future__ import annotations

import os
import logging
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from functools import wraps

logger = logging.getLogger("provider_execution_gate")


# ============================================================
# Execution Gate Constants
# ============================================================

BLOCKED_STATUS = "BLOCKED_REAL_PROVIDER_EXECUTION_NOT_AUTHORIZED"

# 付费外部服务商列表
PAID_EXTERNAL_PROVIDERS = {
    "baidu_translation",    # 百度翻译 API
    "minimax",               # MiniMax API
    "gpt_image2",            # GPT Image 2 API
    "openai",                # OpenAI API
    "any_image_generation",  # 任何外部图片生成 API
    "ozon_api",              # Ozon API
}

# 本地服务商列表（默认可用但可关闭）
LOCAL_PROVIDERS = {
    "rapidocr",              # RapidOCR 本地 OCR
    "opencv_inpainting",     # OpenCV 本地 Inpainting
    "pillow_relayout",       # Pillow 本地俄文排版
    "rembg",                 # rembg 本地背景移除
    "ollama",                # Ollama 本地推理
}


# ============================================================
# Execution Gate Configuration
# ============================================================

@dataclass
class ExecutionGateConfig:
    """执行安全闸配置"""

    # 全局开关：默认禁止真实外部服务商执行
    real_provider_execution_allowed: bool = False

    # 本地服务商开关：默认允许本地执行
    local_provider_execution_allowed: bool = True

    # Ozon API 开关：始终默认禁止
    ozon_api_allowed: bool = False

    # Ozon 导入 payload 预览开关：始终默认禁止
    ozon_import_payload_preview_allowed: bool = False

    # 显式授权的服务商列表（通过参数传入）
    authorized_providers: set = field(default_factory=set)

    # 阻断历史记录
    blocked_calls: list = field(default_factory=list)

    def is_provider_allowed(self, provider_name: str) -> bool:
        """检查服务商是否被授权"""
        # Ozon 相关始终需要显式授权
        if provider_name in {"ozon_api", "ozon_import_payload"}:
            return False  # Ozon 本轮不允许

        # 付费外部服务商检查
        if provider_name in PAID_EXTERNAL_PROVIDERS:
            # 需要全局开关 + 显式授权
            return self.real_provider_execution_allowed and provider_name in self.authorized_providers

        # 本地服务商检查
        if provider_name in LOCAL_PROVIDERS:
            return self.local_provider_execution_allowed

        # 未知服务商默认禁止
        return False

    def block_call(self, provider_name: str, operation: str, reason: str = "") -> Dict[str, Any]:
        """记录阻断调用"""
        blocked_record = {
            "provider": provider_name,
            "operation": operation,
            "status": BLOCKED_STATUS,
            "reason": reason or "未授权的外部服务商调用",
        }
        self.blocked_calls.append(blocked_record)
        logger.warning(f"[安全闸阻断] {provider_name}.{operation}: {blocked_record['status']}")
        return blocked_record


# ============================================================
# Global Execution Gate Instance
# ============================================================

# 全局默认配置：禁止真实执行
_global_gate_config = ExecutionGateConfig()


def get_execution_gate_config() -> ExecutionGateConfig:
    """获取全局执行安全闸配置"""
    return _global_gate_config


def configure_execution_gate(
    real_provider_execution_allowed: bool = False,
    local_provider_execution_allowed: bool = True,
    authorized_providers: Optional[set] = None,
) -> ExecutionGateConfig:
    """配置执行安全闸

    Args:
        real_provider_execution_allowed: 是否允许付费外部服务商真实执行（默认 False）
        local_provider_execution_allowed: 是否允许本地服务商执行（默认 True）
        authorized_providers: 显式授权的服务商列表

    Returns:
        配置后的安全闸实例
    """
    global _global_gate_config

    _global_gate_config = ExecutionGateConfig(
        real_provider_execution_allowed=real_provider_execution_allowed,
        local_provider_execution_allowed=local_provider_execution_allowed,
        authorized_providers=authorized_providers or set(),
    )

    logger.info(f"执行安全闸已配置: real={real_provider_execution_allowed}, local={local_provider_execution_allowed}")

    return _global_gate_config


def reset_execution_gate_to_default() -> ExecutionGateConfig:
    """重置执行安全闸到默认安全状态"""
    return configure_execution_gate(
        real_provider_execution_allowed=False,
        local_provider_execution_allowed=True,
        authorized_providers=None,
    )


# ============================================================
# Provider Execution Decorator
# ============================================================

def gated_provider_call(provider_name: str, operation: str):
    """服务商调用安全闸装饰器

    Args:
        provider_name: 服务商名称
        operation: 操作名称

    Usage:
        @gated_provider_call("gpt_image2", "generate_main_image")
        def generate_main_image(...):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            gate = get_execution_gate_config()

            # 检查授权
            if not gate.is_provider_allowed(provider_name):
                # 返回阻断状态而不是抛出异常
                return {
                    "success": False,
                    "status": BLOCKED_STATUS,
                    "provider": provider_name,
                    "operation": operation,
                    "message": f"服务商 {provider_name} 未被授权执行 {operation}",
                    "hint": "请通过 real_provider_execution_allowed=True 或 --real-provider-execution 参数显式授权",
                }

            # 已授权，执行实际函数
            logger.info(f"[安全闸放行] {provider_name}.{operation}")
            return func(*args, **kwargs)

        return wrapper
    return decorator


# ============================================================
# Explicit Authorization Functions
# ============================================================

def authorize_provider(provider_name: str) -> bool:
    """显式授权单个服务商

    Args:
        provider_name: 服务商名称

    Returns:
        是否成功授权
    """
    gate = get_execution_gate_config()

    if provider_name in PAID_EXTERNAL_PROVIDERS:
        # 付费服务商需要同时启用全局开关
        gate.authorized_providers.add(provider_name)
        logger.info(f"服务商 {provider_name} 已加入授权列表（需要 real_provider_execution_allowed=True 才能生效）")
        return True
    elif provider_name in LOCAL_PROVIDERS:
        # 本地服务商直接授权
        gate.authorized_providers.add(provider_name)
        logger.info(f"本地服务商 {provider_name} 已授权")
        return True
    else:
        logger.warning(f"未知服务商: {provider_name}")
        return False


def authorize_providers_for_real_execution(providers: list) -> ExecutionGateConfig:
    """为真实执行授权一组服务商

    Args:
        providers: 服务商列表

    Returns:
        配置后的安全闸实例
    """
    return configure_execution_gate(
        real_provider_execution_allowed=True,
        authorized_providers=set(providers),
    )


# ============================================================
# Execution Gate Status Report
# ============================================================

def get_execution_gate_status_report() -> Dict[str, Any]:
    """获取执行安全闸状态报告"""
    gate = get_execution_gate_config()

    return {
        "version": "provider_execution_gate_v1",
        "real_provider_execution_allowed": gate.real_provider_execution_allowed,
        "local_provider_execution_allowed": gate.local_provider_execution_allowed,
        "ozon_api_allowed": gate.ozon_api_allowed,
        "ozon_import_payload_preview_allowed": gate.ozon_import_payload_preview_allowed,
        "authorized_providers": list(gate.authorized_providers),
        "paid_external_providers": list(PAID_EXTERNAL_PROVIDERS),
        "local_providers": list(LOCAL_PROVIDERS),
        "blocked_calls_count": len(gate.blocked_calls),
        "recent_blocked_calls": gate.blocked_calls[-10:] if gate.blocked_calls else [],
        "default_status": "SAFE_BLOCK_ALL_PAID_EXTERNAL",
        "hint": "默认安全模式：禁止所有付费外部 API 调用",
    }


def is_real_execution_allowed() -> bool:
    """检查是否允许真实外部执行"""
    return get_execution_gate_config().real_provider_execution_allowed


def is_local_execution_allowed() -> bool:
    """检查是否允许本地执行"""
    return get_execution_gate_config().local_provider_execution_allowed


def is_ozon_api_allowed() -> bool:
    """检查是否允许 Ozon API 调用（本轮始终返回 False）"""
    return False  # 硬编码禁止，本轮不允许


# ============================================================
# CLI Parameter Helper
# ============================================================

def parse_real_execution_flag(flag_value: Optional[str]) -> bool:
    """解析真实执行 CLI 参数

    Args:
        flag_value: CLI 参数值（如 "true", "1", "yes"）

    Returns:
        是否允许真实执行
    """
    if flag_value is None:
        return False

    truthy_values = {"true", "1", "yes", "on", "enabled", "allow"}
    return flag_value.lower() in truthy_values


def configure_from_cli_args(real_provider_execution: Optional[str] = None) -> ExecutionGateConfig:
    """从 CLI 参数配置执行安全闸

    Args:
        real_provider_execution: --real-provider-execution 参数值

    Returns:
        配置后的安全闸实例
    """
    allowed = parse_real_execution_flag(real_provider_execution)

    if allowed:
        logger.warning("[安全警告] 真实外部服务商执行已启用，可能产生付费 API 调用")
        return configure_execution_gate(real_provider_execution_allowed=True)
    else:
        return reset_execution_gate_to_default()