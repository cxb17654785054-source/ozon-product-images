# -*- coding: utf-8 -*-
"""
审计日志模型

用于记录所有自动化操作的执行历史
"""

from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy import String, Text, DateTime, Integer, JSON, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AuditLog(Base):
    """
    审计日志表

    记录所有自动化操作的执行历史
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # 操作信息
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    """操作类型: auto_pricing, auto_publish, ad_optimize, pipeline_run, etc."""

    module: Mapped[str] = mapped_column(String(50), nullable=False)
    """所属模块: scheduler, pipeline, ad_optimizer, etc."""

    # 执行详情
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    """操作详情(JSON字符串)"""

    target_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    """目标ID: sku, campaign_id, job_id 等"""

    target_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    """目标名称: 商品名称、活动名称等"""

    # 变更前后对比
    before_state: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    """变更前状态(JSON字符串)"""

    after_state: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    """变更后状态(JSON字符串)"""

    # 执行结果
    result: Mapped[str] = mapped_column(String(20), default="success")
    """执行结果: success, failed, partial, skipped"""

    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    """错误信息(如果失败)"""

    # 元数据
    triggered_by: Mapped[str] = mapped_column(String(50), default="system")
    """触发来源: system, scheduler, manual, webhook"""

    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    """执行耗时(毫秒)"""

    extra_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    """额外数据(JSON字符串)"""

    # 时间戳
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)

    def __repr__(self):
        return f"<AuditLog {self.id}: {self.action} - {self.result}>"

    @classmethod
    def create_entry(
        cls,
        action: str,
        module: str,
        target_id: Optional[str] = None,
        target_name: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        before_state: Optional[Dict[str, Any]] = None,
        after_state: Optional[Dict[str, Any]] = None,
        result: str = "success",
        error_message: Optional[str] = None,
        triggered_by: str = "system",
        duration_ms: Optional[int] = None,
        extra_data: Optional[Dict[str, Any]] = None,
    ) -> "AuditLog":
        """
        创建审计日志条目

        Args:
            action: 操作类型
            module: 所属模块
            target_id: 目标ID
            target_name: 目标名称
            details: 操作详情
            before_state: 变更前状态
            after_state: 变更后状态
            result: 执行结果
            error_message: 错误信息
            triggered_by: 触发来源
            duration_ms: 执行耗时
            extra_data: 额外数据
        """
        import json

        return cls(
            action=action,
            module=module,
            target_id=target_id,
            target_name=target_name,
            details=json.dumps(details, ensure_ascii=False) if details else None,
            before_state=json.dumps(before_state, ensure_ascii=False) if before_state else None,
            after_state=json.dumps(after_state, ensure_ascii=False) if after_state else None,
            result=result,
            error_message=error_message,
            triggered_by=triggered_by,
            duration_ms=duration_ms,
            extra_data=json.dumps(extra_data, ensure_ascii=False) if extra_data else None,
        )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        import json

        return {
            "id": self.id,
            "action": self.action,
            "module": self.module,
            "target_id": self.target_id,
            "target_name": self.target_name,
            "details": json.loads(self.details) if self.details else None,
            "before_state": json.loads(self.before_state) if self.before_state else None,
            "after_state": json.loads(self.after_state) if self.after_state else None,
            "result": self.result,
            "error_message": self.error_message,
            "triggered_by": self.triggered_by,
            "duration_ms": self.duration_ms,
            "extra_data": json.loads(self.extra_data) if self.extra_data else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AuditLogger:
    """
    审计日志记录器

    提供便捷的审计日志记录方法
    """

    @staticmethod
    async def log_auto_pricing(
        sku: str,
        product_name: str,
        old_price: float,
        new_price: float,
        action: str,
        result: str = "success",
        error: Optional[str] = None,
    ):
        """记录自动调价操作"""
        from app.database import get_db

        async with get_db() as session:
            entry = AuditLog.create_entry(
                action="auto_pricing",
                module="scheduler",
                target_id=sku,
                target_name=product_name,
                details={"action": action, "adjustment_pct": (new_price - old_price) / old_price if old_price > 0 else 0},
                before_state={"price": old_price},
                after_state={"price": new_price},
                result=result,
                error_message=error,
                triggered_by="scheduler",
            )
            session.add(entry)
            await session.commit()

    @staticmethod
    async def log_auto_publish(
        sku: str,
        product_name: str,
        price_rub: float,
        result: str = "success",
        error: Optional[str] = None,
        product_id: Optional[int] = None,
    ):
        """记录自动上架操作"""
        from app.database import get_db

        async with get_db() as session:
            entry = AuditLog.create_entry(
                action="auto_publish",
                module="pipeline",
                target_id=sku,
                target_name=product_name,
                details={"product_id": product_id, "price_rub": price_rub},
                after_state={"product_id": product_id, "status": "published"},
                result=result,
                error_message=error,
                triggered_by="pipeline",
            )
            session.add(entry)
            await session.commit()

    @staticmethod
    async def log_ad_optimization(
        campaign_id: str,
        campaign_name: str,
        action: str,
        old_value: float,
        new_value: float,
        result: str = "success",
        error: Optional[str] = None,
    ):
        """记录广告优化操作"""
        from app.database import get_db

        async with get_db() as session:
            entry = AuditLog.create_entry(
                action="ad_optimization",
                module="ad_optimizer",
                target_id=campaign_id,
                target_name=campaign_name,
                details={"action": action},
                before_state={"bid": old_value},
                after_state={"bid": new_value},
                result=result,
                error_message=error,
                triggered_by="scheduler",
            )
            session.add(entry)
            await session.commit()

    @staticmethod
    async def log_pipeline_run(
        category: str,
        steps_completed: int,
        products_recommended: int,
        auto_published: int = 0,
        result: str = "success",
        error: Optional[str] = None,
    ):
        """记录流水线执行"""
        from app.database import get_db

        async with get_db() as session:
            entry = AuditLog.create_entry(
                action="pipeline_run",
                module="pipeline",
                target_id=category,
                target_name=f"选品-{category}",
                details={
                    "steps_completed": steps_completed,
                    "products_recommended": products_recommended,
                    "auto_published": auto_published,
                },
                result=result,
                error_message=error,
                triggered_by="scheduler" if auto_published > 0 else "manual",
            )
            session.add(entry)
            await session.commit()