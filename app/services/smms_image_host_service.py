# -*- coding: utf-8 -*-
"""
SM.MS Image Host Service - 使用SM.MS作为免费图床

优点：
- 免费5GB空间
- 支持API
- 无需注册即可使用API
- 支持批量上传
- 无需API key

API文档：https://sm.ms/api/v2

Usage:
    service = SMMSImageHostService()
    public_url = await service.upload_image("data/test.jpg")
    # 返回: https://s2.loli.net/2023/.../test.jpg
"""
import requests
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
import time

logger = logging.getLogger("services.smms_image_host")


@dataclass
class SMMSResult:
    """上传结果"""
    success: bool = False
    public_url: Optional[str] = None
    delete_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    error: Optional[str] = None


class SMMSImageHostService:
    """SM.MS图床服务"""

    def __init__(self, api_token: Optional[str] = None):
        """
        初始化

        Args:
            api_token: SM.MS API token（可选，免费版无需token）
        """
        self.api_token = api_token
        self.api_url = "https://sm.ms/api/v2/upload"

        logger.info(f"SM.MS图床服务初始化")

    async def upload_image(
        self,
        local_path: str
    ) -> SMMSResult:
        """
        上传图片到SM.MS

        Args:
            local_path: 本地图片路径

        Returns:
            SMMSResult
        """
        result = SMMSResult()

        try:
            local_file = Path(local_path)
            if not local_file.exists():
                result.error = f"本地文件不存在: {local_path}"
                logger.error(result.error)
                return result

            # 检查文件大小（5MB限制）
            file_size = local_file.stat().st_size
            if file_size > 5 * 1024 * 1024:
                result.error = f"文件过大: {file_size / 1024 / 1024:.2f}MB（限制5MB）"
                logger.error(result.error)
                return result

            logger.info(f"上传图片: {local_path} ({file_size / 1024:.2f}KB)")

            # 构建请求
            headers = {}
            if self.api_token:
                headers['Authorization'] = self.api_token

            # 发送文件
            with open(local_file, 'rb') as f:
                files = {'smfile': (local_file.name, f, 'image/jpeg')}

                response = requests.post(
                    self.api_url,
                    headers=headers,
                    files=files,
                    timeout=30
                )

            if response.status_code != 200:
                result.error = f"API错误: {response.status_code} - {response.text[:200]}"
                logger.error(result.error)
                return result

            # 解析响应
            data = response.json()

            if data.get('success'):
                url_data = data['data']

                result.success = True
                result.public_url = url_data.get('url')
                result.delete_url = url_data.get('delete')
                result.thumbnail_url = url_data.get('thumb')

                logger.info(f"✅ 上传成功: {result.public_url}")

            elif data.get('code') == 'image_repeated':
                # 图片已存在，返回现有URL
                result.success = True
                result.public_url = data.get('images')
                logger.warning(f"图片已存在，使用现有URL: {result.public_url}")

            else:
                error_msg = data.get('message', 'Unknown error')
                result.error = f"上传失败: {error_msg}"
                logger.error(result.error)

        except requests.Timeout:
            result.error = "请求超时"
            logger.error(result.error)

        except Exception as e:
            result.error = str(e)
            logger.error(f"上传异常: {e}")

        return result


# 测试代码
async def test_smms_upload():
    """测试SM.MS上传"""
    from pathlib import Path

    # 测试图片
    test_image = Path("data/test_real_upload/5330755131/downloaded/image_1.jpg")

    if not test_image.exists():
        print(f"测试图片不存在: {test_image}")
        return

    # 创建服务（无API token）
    service = SMMSImageHostService()

    # 上传
    result = await service.upload_image(str(test_image))

    if result.success:
        print(f"✅ 上传成功!")
        print(f"   公网URL: {result.public_url}")
        print(f"   缩略图: {result.thumbnail_url}")
    else:
        print(f"❌ 上传失败: {result.error}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_smms_upload())