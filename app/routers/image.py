# -*- coding: utf-8 -*-
"""
图片处理 API 路由
提供商品图片的白底化、尺寸规范、合规检测、压缩优化等功能
"""

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from typing import Optional, List
import logging
import os
import uuid

from app.services.image_processor import image_processor

logger = logging.getLogger("image.api")

router = APIRouter(prefix="/api/image", tags=["image"])


# ─── 请求模型 ─────────────────────────────────────────────

class ImageProcessRequest(BaseModel):
    """图片处理请求（URL方式）"""
    image_url: str = Field(..., description="图片URL")
    operations: List[str] = Field(["remove_bg", "resize", "compress"], description="操作列表")
    output_format: str = Field("PNG", description="输出格式")
    quality: int = Field(85, description="压缩质量", ge=1, le=100)


class ImageValidateRequest(BaseModel):
    """图片合规检测请求"""
    image_url: str = Field(..., description="图片URL")


# ─── API接口 ─────────────────────────────────────────────

@router.post("/process")
async def process_image_url(req: ImageProcessRequest) -> dict:
    """
    图片处理（URL方式）

    支持的操作：
    - remove_bg: 背景抠除+白底化
    - resize: 尺寸规范化（1200x1200）
    - compress: 压缩优化
    - validate: 合规检测
    """
    try:
        result = await image_processor.process_image(
            image_source=req.image_url,
            operations=req.operations,
            output_format=req.output_format,
            quality=req.quality,
        )
        return result
    except Exception as e:
        logger.error(f"图片处理失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/upload")
async def upload_and_process(
    file: UploadFile = File(...),
    operations: str = Form("remove_bg,resize,compress"),
    quality: int = Form(85),
) -> dict:
    """
    图片上传处理（文件上传方式）

    上传图片并自动处理
    """
    try:
        # 保存上传的文件
        temp_path = image_processor.temp_dir / f"upload_{uuid.uuid4().hex}_{file.filename}"

        with open(temp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # 处理图片
        ops = [op.strip() for op in operations.split(",") if op.strip()]

        result = await image_processor.process_image(
            image_source=str(temp_path),
            operations=ops,
            quality=quality,
        )

        # 清理临时文件
        if os.path.exists(temp_path):
            os.remove(temp_path)

        return result

    except Exception as e:
        logger.error(f"图片上传处理失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/remove-bg")
async def remove_background(
    file: UploadFile = File(...),
) -> dict:
    """
    背景抠除

    将图片背景替换为纯白色
    """
    try:
        # 保存上传的文件
        temp_path = image_processor.temp_dir / f"upload_{uuid.uuid4().hex}_{file.filename}"

        with open(temp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # 只执行背景抠除
        result = await image_processor.process_image(
            image_source=str(temp_path),
            operations=["remove_bg"],
        )

        # 清理临时文件
        if os.path.exists(temp_path):
            os.remove(temp_path)

        return result

    except Exception as e:
        logger.error(f"背景抠除失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/resize")
async def resize_image(
    file: UploadFile = File(...),
    target_width: int = Form(1200),
    target_height: int = Form(1200),
) -> dict:
    """
    尺寸规范化

    调整图片尺寸到指定大小
    """
    try:
        # 保存上传的文件
        temp_path = image_processor.temp_dir / f"upload_{uuid.uuid4().hex}_{file.filename}"

        with open(temp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # 执行尺寸调整
        result = await image_processor.process_image(
            image_source=str(temp_path),
            operations=["resize"],
        )

        # 清理临时文件
        if os.path.exists(temp_path):
            os.remove(temp_path)

        return result

    except Exception as e:
        logger.error(f"尺寸调整失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/validate")
async def validate_image(
    file: UploadFile = File(...),
) -> dict:
    """
    合规检测

    检查图片是否符合Ozon要求
    """
    try:
        # 保存上传的文件
        temp_path = image_processor.temp_dir / f"upload_{uuid.uuid4().hex}_{file.filename}"

        with open(temp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # 执行合规检测
        result = await image_processor.process_image(
            image_source=str(temp_path),
            operations=["validate"],
        )

        # 清理临时文件
        if os.path.exists(temp_path):
            os.remove(temp_path)

        return {
            "success": True,
            "is_compliant": len(result.get("violations", [])) == 0,
            "violations": result.get("violations", []),
        }

    except Exception as e:
        logger.error(f"合规检测失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/compress")
async def compress_image(
    file: UploadFile = File(...),
    quality: int = Form(85),
) -> dict:
    """
    图片压缩

    压缩图片以减小文件大小
    """
    try:
        # 保存上传的文件
        temp_path = image_processor.temp_dir / f"upload_{uuid.uuid4().hex}_{file.filename}"

        with open(temp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # 执行压缩
        result = await image_processor.process_image(
            image_source=str(temp_path),
            operations=["compress"],
            quality=quality,
        )

        # 清理临时文件
        if os.path.exists(temp_path):
            os.remove(temp_path)

        return result

    except Exception as e:
        logger.error(f"图片压缩失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/ozon-requirements")
async def get_ozon_requirements() -> dict:
    """
    Ozon图片要求说明

    返回Ozon平台对商品图片的具体要求
    """
    requirements = await image_processor.get_ozon_requirements()
    return {"success": True, "data": requirements}


@router.get("/health")
async def health_check():
    """健康检查"""
    return {
        "success": True,
        "service": "image_processor",
        "temp_dir": str(image_processor.temp_dir),
    }
