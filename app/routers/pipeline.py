# -*- coding: utf-8 -*-
"""
选品流水线API路由
一键自动完成从选品到上架的所有流程
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime

# from selection.pipeline_engine import ProductSelectionPipeline, ScoredProduct

router = APIRouter(prefix="/api/pipeline", tags=["选品流水线"])


# ─────────────────────────────────────────────────────────────────────────────
# 请求模型
# ─────────────────────────────────────────────────────────────────────────────

class PipelineStartRequest(BaseModel):
    """启动流水线"""
    category_cn: str = Field(..., description="中文品类名", min_length=1)
    category_ru: str = Field("", description="俄语品类名")


class PipelineStep1Request(BaseModel):
    """Step1: 蓝海分析"""
    category_cn: str
    category_ru: str = ""


class PipelineStep2Request(BaseModel):
    """Step2: 货源搜索"""
    category_cn: str


class PipelineStep3Request(BaseModel):
    """Step3: 多维漏斗（可指定参数微调）"""
    min_score: float = Field(60, description="最低蓝海评分", ge=0, le=100)
    min_margin: float = Field(0.2, description="最低利润率", ge=0, le=1)
    max_price_cny: float = Field(200, description="最高采购价(CNY)")


class PipelineStep4Request(BaseModel):
    """Step4: 推荐商品（可指定参数微调）"""
    limit: int = Field(5, description="推荐商品数量", ge=1, le=20)


class PipelineStep5Request(BaseModel):
    """Step5: AI内容生成"""
    products: List[Dict[str, Any]] = Field(..., description="商品列表")


class PipelineStep6Request(BaseModel):
    """Step6: 生成上架文件"""
    items: List[Dict[str, Any]] = Field(..., description="已生成内容的商品列表")


class PipelineStep7Request(BaseModel):
    """Step7: 自动上架"""
    auto_publish: bool = Field(False, description="是否自动上架（默认False，guarded-submit模式：系统自动gate检查，有blocker自动停止）")


class PipelineRunAllRequest(BaseModel):
    """一键运行完整流水线（含上架）"""
    category_cn: str = Field(..., description="中文品类名", min_length=1)
    category_ru: str = Field("", description="俄语品类名")
    auto_publish: bool = Field(False, description="是否自动上架（默认False，建议先测试）")


# ─────────────────────────────────────────────────────────────────────────────
# 流水线状态管理
# ─────────────────────────────────────────────────────────────────────────────

class PipelineState:
    """流水线状态（会话级）"""

    def __init__(self):
        self.pipeline: Optional[ProductSelectionPipeline] = None
        self.category = ""
        self.scored_products: List[ScoredProduct] = []
        self.recommended_products: List[Dict] = []
        self.content_generated: List[Dict] = []
        self.started_at: Optional[str] = None
        self.completed_steps: List[int] = []

    def reset(self):
        self.pipeline = None
        self.category = ""
        self.scored_products = []
        self.recommended_products = []
        self.content_generated = []
        self.started_at = None
        self.completed_steps = []


# 全局状态（单用户场景）
_pipeline_state = PipelineState()


# ─────────────────────────────────────────────────────────────────────────────
# API端点
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/start")
async def start_pipeline(req: PipelineStartRequest) -> Dict[str, Any]:
    """
    启动选品流水线

    一键自动完成：
    1. 蓝海分析（抖音/VK/1688信号）
    2. 1688货源搜索
    3. 多维漏斗筛选
    4. 推荐上架商品
    """
    raise HTTPException(
        status_code=410,
        detail="Legacy pipeline API is disabled. Use /selection/manual and /api/listing-preflight/from-collected/{product_id}.",
    )

    # 重置状态
    _pipeline_state.reset()

    # 创建流水线
    pipeline = ProductSelectionPipeline()
    _pipeline_state.pipeline = pipeline
    _pipeline_state.category = req.category_cn
    _pipeline_state.started_at = datetime.now().isoformat()

    try:
        # 运行完整流水线
        result = await pipeline.run_full_pipeline(
            category=req.category_cn,
            ru_name=req.category_ru,
        )

        # 保存结果
        _pipeline_state.scored_products = pipeline.scored_products
        _pipeline_state.recommended_products = result["steps"][3].get("recommendations", [])
        _pipeline_state.completed_steps = [1, 2, 3, 4]

        # 简化返回
        return {
            "success": True,
            "category": req.category_cn,
            "status": "completed",
            "summary": {
                "signals_found": len(result["steps"][0].get("signals", [])),
                "supply_sources": len(result["steps"][1].get("sources", [])),
                "candidates": result["steps"][2].get("summary", {}),
                "recommendations": len(_pipeline_state.recommended_products),
            },
            "recommendations": _pipeline_state.recommended_products,
            "pipeline_id": _pipeline_state.started_at,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"流水线执行失败: {str(e)}")


@router.get("/status")
async def get_pipeline_status() -> Dict[str, Any]:
    """获取流水线当前状态"""
    return {
        "active": _pipeline_state.pipeline is not None,
        "category": _pipeline_state.category,
        "started_at": _pipeline_state.started_at,
        "completed_steps": _pipeline_state.completed_steps,
        "recommendations_count": len(_pipeline_state.recommended_products),
        "content_generated_count": len(_pipeline_state.content_generated),
    }


@router.post("/step1-analysis")
async def pipeline_step1(req: PipelineStep1Request) -> Dict[str, Any]:
    """Step1: 蓝海分析"""
    if not _pipeline_state.pipeline:
        _pipeline_state.pipeline = ProductSelectionPipeline()
        _pipeline_state.category = req.category_cn

    result = await _pipeline_state.pipeline.step1_blue_ocean_analysis()
    return {"success": True, "step": 1, "data": result}


@router.post("/step2-supply")
async def pipeline_step2(req: PipelineStep2Request) -> Dict[str, Any]:
    """Step2: 1688货源搜索"""
    if not _pipeline_state.pipeline:
        _pipeline_state.pipeline = ProductSelectionPipeline()

    _pipeline_state.pipeline.category = req.category_cn
    result = await _pipeline_state.pipeline.step2_search_supply()
    return {"success": True, "step": 2, "data": result}


@router.post("/step3-filter")
async def pipeline_step3(req: PipelineStep3Request) -> Dict[str, Any]:
    """Step3: 多维漏斗筛选"""
    if not _pipeline_state.pipeline:
        raise HTTPException(status_code=400, detail="请先执行Step1和Step2")

    result = await _pipeline_state.pipeline.step3_multi_dimension_filter()

    # 应用过滤参数
    filtered = [
        p for p in _pipeline_state.pipeline.scored_products
        if p.blue_ocean_score >= req.min_score
        and p.margin_pct >= req.min_margin
        and p.purchase_price_cny <= req.max_price_cny
    ]

    _pipeline_state.scored_products = filtered

    return {
        "success": True,
        "step": 3,
        "filter_params": {
            "min_score": req.min_score,
            "min_margin": f"{req.min_margin:.0%}",
            "max_price": req.max_price_cny,
        },
        "filtered_count": len(filtered),
        "candidates": [
            {
                "name": p.category_cn[:40],
                "score": p.blue_ocean_score,
                "price": p.purchase_price_cny,
                "margin": f"{p.margin_pct:.0%}",
                "verdict": p.verdict_label,
            }
            for p in filtered[:15]
        ],
    }


@router.post("/step4-recommend")
async def pipeline_step4(req: PipelineStep4Request) -> Dict[str, Any]:
    """Step4: 推荐上架商品"""
    if not _pipeline_state.pipeline:
        raise HTTPException(status_code=400, detail="请先完成前面步骤")

    # 使用pipeline的推荐
    await _pipeline_state.pipeline.step4_recommend_products()

    recommendations = _pipeline_state.pipeline.scored_products[:req.limit]

    _pipeline_state.recommended_products = [
        {
            "rank": i + 1,
            "name": p.category_cn[:50],
            "purchase_price_cny": p.purchase_price_cny,
            "suggested_price_rub": round(p.purchase_price_cny * 5 * 12.5),
            "margin_pct": f"{p.margin_pct:.0%}",
            "blue_score": p.blue_ocean_score,
            "verdict": p.verdict_label,
        }
        for i, p in enumerate(recommendations)
    ]

    return {
        "success": True,
        "step": 4,
        "recommendations": _pipeline_state.recommended_products,
    }


@router.post("/step5-content")
async def pipeline_step5(req: PipelineStep5Request) -> Dict[str, Any]:
    """Step5: AI内容生成"""
    result = await _pipeline_state.pipeline.step5_generate_content(req.products)
    _pipeline_state.content_generated = result.get("items", [])
    return {"success": True, "step": 5, "data": result}


@router.post("/step6-upload")
async def pipeline_step6(req: PipelineStep6Request) -> Dict[str, Any]:
    """Step6: 生成批量上架文件"""
    result = await _pipeline_state.pipeline.step6_generate_upload_file(req.items)
    return {
        "success": True,
        "step": 6,
        "file": {
            "path": result.get("file_path", ""),
            "rows": result.get("row_count", 0),
        }
    }


@router.post("/run-all")
async def pipeline_run_all(req: PipelineStartRequest) -> Dict[str, Any]:
    """一键运行完整流水线"""
    return await start_pipeline(req)


@router.get("/recommendations")
async def get_recommendations() -> Dict[str, Any]:
    """获取当前推荐的商品列表"""
    if not _pipeline_state.recommended_products:
        return {"success": False, "recommendations": [], "message": "无可用推荐，请先运行流水线"}

    return {
        "success": True,
        "count": len(_pipeline_state.recommended_products),
        "recommendations": _pipeline_state.recommended_products,
    }


@router.get("/candidates")
async def get_candidates() -> Dict[str, Any]:
    """获取当前候选商品列表"""
    if not _pipeline_state.scored_products:
        return {"success": False, "candidates": [], "message": "无候选商品"}

    return {
        "success": True,
        "count": len(_pipeline_state.scored_products),
        "candidates": [
            {
                "name": p.category_cn[:40],
                "score": p.blue_ocean_score,
                "price": p.purchase_price_cny,
                "margin": f"{p.margin_pct:.0%}",
                "verdict": p.verdict_label,
                "ozon_competition": p.ozon_competition,
                "supply_count": p.supply_count,
            }
            for p in _pipeline_state.scored_products[:30]
        ],
    }


@router.post("/generate-content")
async def generate_content_for_recommendations() -> Dict[str, Any]:
    """为推荐商品一键生成AI内容"""
    if not _pipeline_state.recommended_products:
        raise HTTPException(status_code=400, detail="无可用推荐商品")

    # 合并推荐商品信息
    products = [
        {
            "name": p["name"],
            "purchase_price_cny": p.get("purchase_price_cny", 20),
            "suggested_price_rub": p.get("suggested_price_rub", 0),
        }
        for p in _pipeline_state.recommended_products
    ]

    return await pipeline_step5(products)


@router.post("/generate-upload-file")
async def generate_upload_file() -> Dict[str, Any]:
    """为一键生成上架文件"""
    if not _pipeline_state.content_generated:
        # 如果没有生成内容，先用推荐商品生成
        if not _pipeline_state.recommended_products:
            raise HTTPException(status_code=400, detail="无可用数据")

        products = [
            {
                "name": p["name"],
                "purchase_price_cny": p.get("purchase_price_cny", 20),
                "suggested_price_rub": p.get("suggested_price_rub", 0),
            }
            for p in _pipeline_state.recommended_products
        ]

        # 先生成内容
        content_result = await pipeline_step5(products)
        _pipeline_state.content_generated = content_result.get("data", {}).get("items", [])

    # 生成上架文件
    return await pipeline_step6(_pipeline_state.content_generated)


# ─────────────────────────────────────────────────────────────────────────────
# 流水线说明
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/info")
async def get_pipeline_info() -> Dict[str, Any]:
    """获取流水线说明"""
    return {
        "name": "Ozon选品上架流水线",
        "description": "一键自动完成从选品到上架的所有流程",
        "steps": [
            {
                "step": 1,
                "name": "蓝海分析",
                "description": "收集抖音/VK/1688/Yandex信号源数据",
                "sources": ["douyin", "vk", "1688"],
            },
            {
                "step": 2,
                "name": "1688货源搜索",
                "description": "搜索1688供应商获取价格和销量",
            },
            {
                "step": 3,
                "name": "多维漏斗",
                "description": "按评分、利润率、竞争度过滤",
            },
            {
                "step": 4,
                "name": "推荐上架商品",
                "description": "精选高质量商品推荐上架",
            },
            {
                "step": 5,
                "name": "AI内容生成",
                "description": "生成俄语标题、描述、搜索词",
            },
            {
                "step": 6,
                "name": "批量上架文件",
                "description": "生成Excel/CSV用于批量上传",
            },
            {
                "step": 7,
                "name": "自动上架",
                "description": "自动上架到Ozon（auto_publish=False时为guarded-submit模式：系统自动gate检查）",
            },
        ],
        "usage": {
            "quick": "POST /api/pipeline/run-all",
            "full_with_publish": "POST /api/pipeline/run-all-with-publish",
            "step_by_step": "POST /api/pipeline/step1-analysis 等",
            "get_status": "GET /api/pipeline/status",
        },
        "note": "Step 7（自动上架）默认使用guarded-submit模式，系统自动执行gate检查，有blocker自动停止，无blocker才进入发布流程"
    }


# ─────────────────────────────────────────────────────────────────────────────
# Step 7: 自动上架
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/step7-publish")
async def pipeline_step7(req: PipelineStep7Request) -> Dict[str, Any]:
    """
    Step 7: 自动上架到Ozon

    执行前需要先执行Step 5 (AI内容生成) 生成商品内容

    Args:
        auto_publish: 是否自动上架
            - False (默认): guarded-submit模式，系统自动gate检查，有blocker自动停止
            - True: 直接自动上架（需确保数据正确）
    """
    if not _pipeline_state.pipeline:
        raise HTTPException(status_code=400, detail="请先启动流水线")

    if not _pipeline_state.content_generated:
        # 如果没有生成内容，使用推荐商品生成
        if not _pipeline_state.recommended_products:
            raise HTTPException(status_code=400, detail="无可用商品，请先运行Step 1-5")

        # 生成AI内容
        products = [
            {
                "name": p["name"],
                "purchase_price_cny": p.get("purchase_price_cny", 20),
                "suggested_price_rub": p.get("suggested_price_rub", 0),
            }
            for p in _pipeline_state.recommended_products
        ]
        content_result = await _pipeline_state.pipeline.step5_generate_content(products)
        _pipeline_state.content_generated = content_result.get("items", [])

    # 执行Step 7
    result = await _pipeline_state.pipeline.step7_publish_to_ozon(
        items=_pipeline_state.content_generated,
        auto_publish=req.auto_publish,
    )

    _pipeline_state.completed_steps.append(7)

    return {
        "success": True,
        "step": 7,
        "auto_publish": req.auto_publish,
        "mode": "auto_publish" if req.auto_publish else "guarded_submit",
        "data": result,
    }


@router.post("/run-all-with-publish")
async def pipeline_run_all_with_publish(req: PipelineRunAllRequest) -> Dict[str, Any]:
    """
    一键运行完整流水线 + 自动上架

    这是最完整的流水线，包含Step 1-7

    Args:
        category_cn: 中文品类名
        category_ru: 俄语品类名（可选）
        auto_publish: 是否自动上架
            - False (默认): guarded-submit模式，系统自动gate检查，无blocker才进入发布准备
            - True: 直接自动上架（建议先测试）
    """
    # 重置状态
    _pipeline_state.reset()

    # 创建流水线
    pipeline = ProductSelectionPipeline()
    _pipeline_state.pipeline = pipeline
    _pipeline_state.category = req.category_cn
    _pipeline_state.started_at = datetime.now().isoformat()

    try:
        # 运行完整流水线 + 上架
        result = await pipeline.run_full_pipeline_with_publish(
            category=req.category_cn,
            ru_name=req.category_ru,
            auto_publish=req.auto_publish,
        )

        # 提取结果
        step7 = result["steps"][6] if len(result["steps"]) > 6 else {}

        _pipeline_state.completed_steps = [1, 2, 3, 4, 5, 6, 7]
        if step7.get("published"):
            _pipeline_state.recommended_products = step7["published"]

        # 简化返回
        return {
            "success": True,
            "mode": "auto_publish" if req.auto_publish else "guarded_submit",
            "category": req.category_cn,
            "status": "completed",
            "summary": {
                "signals_found": len(result["steps"][0].get("signals", [])) if len(result["steps"]) > 0 else 0,
                "supply_sources": len(result["steps"][1].get("sources", [])) if len(result["steps"]) > 1 else 0,
                "candidates": result["steps"][2].get("summary", {}) if len(result["steps"]) > 2 else {},
                "recommendations": len(result["steps"][3].get("recommendations", [])) if len(result["steps"]) > 3 else 0,
                "content_generated": len(result["steps"][4].get("items", [])) if len(result["steps"]) > 4 else 0,
                "upload_file": result["steps"][5].get("file_path", "") if len(result["steps"]) > 5 else "",
            },
            "publish_summary": step7.get("summary", {}),
            "published": step7.get("published", []),
            "pending_review": step7.get("pending_review", []),
            "failed": step7.get("failed", []),
            "pipeline_id": _pipeline_state.started_at,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"流水线执行失败: {str(e)}")


@router.get("/pending-review")
async def get_pending_review_products() -> Dict[str, Any]:
    """
    获取待审核的上架商品列表

    在guarded-submit模式下，Step 7会生成待gate检查的商品列表
    """
    if not _pipeline_state.pipeline:
        raise HTTPException(status_code=400, detail="请先运行流水线")

    # 获取step7结果中的pending_review
    # 由于pipeline状态可能已更新，需要重新获取
    return {
        "success": True,
        "mode": "guarded_submit",
        "products": _pipeline_state.content_generated,
        "total": len(_pipeline_state.content_generated),
    }


@router.post("/confirm-publish")
async def confirm_publish_products(
    skus: List[str] = None,
    publish_all: bool = False,
) -> Dict[str, Any]:
    """
    确认上架商品（guarded-submit模式）

    Args:
        skus: 要上架的SKU列表
        publish_all: 是否全部上架
    """
    if not _pipeline_state.pipeline:
        raise HTTPException(status_code=400, detail="请先运行流水线")

    if not _pipeline_state.content_generated:
        raise HTTPException(status_code=400, detail="无待审核商品")

    # 根据选择执行上架
    if publish_all:
        items_to_publish = _pipeline_state.content_generated
    else:
        if not skus:
            raise HTTPException(status_code=400, detail="请指定要上架的SKU")
        items_to_publish = [
            item for item in _pipeline_state.content_generated
            if item.get("sku") in skus
        ]

    # 执行上架
    result = await _pipeline_state.pipeline.step7_publish_to_ozon(
        items=items_to_publish,
        auto_publish=True,
    )

    return {
        "success": True,
        "confirmed": len(items_to_publish),
        "published": result.get("published", []),
        "failed": result.get("failed", []),
    }
