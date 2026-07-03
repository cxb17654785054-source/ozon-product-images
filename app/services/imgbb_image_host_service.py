# -*- coding: utf-8 -*-
"""
ImgBB Image Host Service - 使用ImgBB作为免费图床

优点：
- 完全免费
- 无需注册即可使用（有速率限制）
- 支持API上传
- 永久保存
- 全球CDN加速

API文档：https://api.imgbb.com/

Usage:
    service = ImgBBImageHostService(api_key="your_key")
    public_url = await service.upload_image("data/test.jpg")
    # 返回: https://i.ibb.co/xxxxx/test.jpg
"""
import requests
import base64
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger("services.imgbb_image_host")


@dataclass
class ImgBBResult:
    """上传结果"""
    success: bool = False
    public_url: Optional[str] = None
    delete_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    error: Optional[str] = None


class ImgBBImageHostService:
    """ImgBB图床服务"""

    def __init__(self, api_key: Optional[str] = None):
        """
        初始化

        Args:
            api_key: ImgBB API key（可选，无key有速率限制）
        """
        self.api_key = api_key
        self.api_url = "https://api.imgbb.com/1/upload"

        if not api_key:
            logger.warning("未提供API key，将使用匿名上传（有速率限制）")

        logger.info(f"ImgBB图床服务初始化")

    async def upload_image(
        self,
        local_path: str,
        expiration: Optional[int] = None
    ) -> ImgBBResult:
        """
        上传图片到ImgBB

        Args:
            local_path: 本地图片路径
            expiration: 过期时间（秒），None表示永久保存

        Returns:
            ImgBBResult
        """
        result = ImgBBResult()

        try:
            local_file = Path(local_path)
            if not local_file.exists():
                result.error = f"本地文件不存在: {local_path}"
                logger.error(result.error)
                return result

            # 检查文件大小（32MB限制）
            file_size = local_file.stat().st_size
            if file_size > 32 * 1024 * 1024:
                result.error = f"文件过大: {file_size / 1024 / 1024:.2f}MB（限制32MB）"
                logger.error(result.error)
                return result

            logger.info(f"上传图片: {local_path} ({file_size / 1024:.2f}KB)")

            # Base64编码图片
            with open(local_file, 'rb') as f:
                image_data = base64.b64encode(f.read()).decode('utf-8')

            # 构建请求
            payload = {
                'image': image_data,
            }

            if self.api_key:
                payload['key'] = self.api_key

            if expiration:
                payload['expiration'] = expiration

            # 发送请求
            response = requests.post(
                self.api_url,
                data=payload,
                timeout=30
            )

            if response.status_code != 200:
                result.error = f"API错误: {response.status_code} - {response.text[:200]}"
                logger.error(result.error)
                return result

            # 解析响应
            data = response.json()

            if data.get('status') == 200 and 'data' in data:
                url_data = data['data']

                result.success = True
                result.public_url = url_data.get('url')
                result.delete_url = url_data.get('delete_url')
                result.thumbnail_url = url_data.get('thumb', {}).get('url')

                logger.info(f"✅ 上传成功: {result.public_url}")
                logger.info(f"   缩略图: {result.thumbnail_url}")

            else:
                error_msg = data.get('error', {}).get('message', 'Unknown error')
                result.error = f"上传失败: {error_msg}"
                logger.error(result.error)

        except requests.Timeout:
            result.error = "请求超时"
            logger.error(result.error)

        except Exception as e:
            result.error = str(e)
            logger.error(f"上传异常: {e}")

        return result

    def upload_image_sync(
        self,
        local_path: str,
        expiration: Optional[int] = None
    ) -> ImgBBResult:
        """
        同步上传图片

        Args:
            local_path: 本地图片路径
            expiration: 过期时间（秒）

        Returns:
            ImgBBResult
        """
        import asyncio
        return asyncio.run(self.upload_image(local_path, expiration))


# 测试代码
async def test_imgbb_upload():
    """测试ImgBB上传"""
    import sys
    from pathlib import Path

    # 测试图片
    test_image = Path("data/test_real_upload/5330755131/downloaded/image_1.jpg")

    if not test_image.exists():
        print(f"测试图片不存在: {test_image}")
        return

    # 创建服务（无API key）
    service = ImgBBImageHostService()

    # 上传
    result = await service.upload_image(str(test_image))

    if result.success:
        print(f"✅ 上传成功!")
        print(f"   公网URL: {result.public_url}")
        print(f"   缩略图: {result.thumbnail_url}")
        print(f"   删除URL: {result.delete_url}")
    else:
        print(f"❌ 上传失败: {result.error}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_imgbb_upload())