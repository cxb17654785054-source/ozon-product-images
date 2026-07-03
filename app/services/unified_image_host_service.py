# -*- coding: utf-8 -*-
"""
Unified Image Host Service - 统一图床服务接口

支持多种图床方案：
1. GitHub图床（免费，需推送）
2. 阿里云OSS（稳定，付费）
3. ImgBB（免费，需API key）
4. SM.MS（免费，需注册）
5. 本地HTTP服务器（适合测试）

Usage:
    service = UnifiedImageHostService(
        provider="github",
        config={
            "github_user": "xxx",
            "repo_name": "xxx"
        }
    )

    public_url = await service.upload_image(
        local_path="data/test.jpg",
        product_id=123
    )
"""
import logging
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger("services.unified_image_host")


class ImageHostProvider(Enum):
    """图床提供商"""
    GITHUB = "github"
    ALIYUN_OSS = "aliyun_oss"
    IMGBB = "imgbb"
    SMMS = "smms"
    LOCAL_HTTP = "local_http"


@dataclass
class UploadResult:
    """上传结果"""
    success: bool = False
    public_url: Optional[str] = None
    provider: Optional[str] = None
    error: Optional[str] = None


class UnifiedImageHostService:
    """统一图床服务"""

    def __init__(
        self,
        provider: str = "github",
        config: Dict[str, Any] = None
    ):
        """
        初始化

        Args:
            provider: 图床提供商（github/aliyun_oss/imgbb/smms/local_http）
            config: 配置参数
        """
        self.provider = ImageHostProvider(provider)
        self.config = config or {}

        # 初始化对应的图床服务
        self._service = self._init_service()

        logger.info(f"统一图床服务初始化: {provider}")

    def _init_service(self):
        """初始化图床服务"""
        if self.provider == ImageHostProvider.GITHUB:
            from app.services.github_image_host_service import GitHubImageHostService

            return GitHubImageHostService(
                github_user=self.config.get("github_user", "cxb17654785054-source"),
                repo_name=self.config.get("repo_name", "ozon-product-images"),
                branch=self.config.get("branch", "main")
            )

        elif self.provider == ImageHostProvider.ALIYUN_OSS:
            from app.services.aliyun_oss_image_host_service import AliyunOSSImageHostService

            return AliyunOSSImageHostService(
                access_key_id=self.config.get("access_key_id"),
                access_key_secret=self.config.get("access_key_secret"),
                bucket_name=self.config.get("bucket_name"),
                endpoint=self.config.get("endpoint", "oss-cn-shenzhen.aliyuncs.com"),
                domain=self.config.get("domain")
            )

        elif self.provider == ImageHostProvider.IMGBB:
            from app.services.imgbb_image_host_service import ImgBBImageHostService

            return ImgBBImageHostService(
                api_key=self.config.get("api_key")
            )

        elif self.provider == ImageHostProvider.SMMS:
            from app.services.smms_image_host_service import SMMSImageHostService

            return SMMSImageHostService(
                api_token=self.config.get("api_token")
            )

        elif self.provider == ImageHostProvider.LOCAL_HTTP:
            from app.services.temp_http_server import TemporaryHTTPServer

            return TemporaryHTTPServer(
                port=self.config.get("port", 8000),
                image_dir=self.config.get("image_dir", "product-images")
            )

        else:
            raise ValueError(f"不支持的图床提供商: {self.provider}")

    async def upload_image(
        self,
        local_path: str,
        product_id: Optional[int] = None,
        image_type: str = "main",
        **kwargs
    ) -> UploadResult:
        """
        上传图片

        Args:
            local_path: 本地图片路径
            product_id: 商品ID
            image_type: 图片类型
            **kwargs: 其他参数

        Returns:
            UploadResult
        """
        result = UploadResult(provider=self.provider.value)

        try:
            # 根据不同的provider调用对应的方法
            if self.provider == ImageHostProvider.GITHUB:
                upload_result = await self._service.upload_image(
                    local_path=local_path,
                    product_id=product_id,
                    image_type=image_type
                )

                result.success = upload_result.success
                result.public_url = upload_result.public_url
                result.error = upload_result.error

            elif self.provider == ImageHostProvider.ALIYUN_OSS:
                upload_result = await self._service.upload_image(
                    local_path=local_path,
                    product_id=product_id,
                    image_type=image_type
                )

                result.success = upload_result.success
                result.public_url = upload_result.public_url
                result.error = upload_result.error

            elif self.provider == ImageHostProvider.IMGBB:
                upload_result = await self._service.upload_image(
                    local_path=local_path
                )

                result.success = upload_result.success
                result.public_url = upload_result.public_url
                result.error = upload_result.error

            elif self.provider == ImageHostProvider.SMMS:
                upload_result = await self._service.upload_image(
                    local_path=local_path
                )

                result.success = upload_result.success
                result.public_url = upload_result.public_url
                result.error = upload_result.error

            elif self.provider == ImageHostProvider.LOCAL_HTTP:
                # 本地HTTP服务器需要先启动
                if not self._service._running:
                    self._service.start()

                # 复制图片到服务器目录
                import hashlib
                from datetime import datetime

                local_file = Path(local_path)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                file_hash = hashlib.md5(local_file.read_bytes()).hexdigest()[:8]
                filename = f"{product_id}_{image_type}_{timestamp}_{file_hash}{local_file.suffix}"

                url = self._service.copy_image_to_server(local_path, filename)

                result.success = True
                result.public_url = url

            if result.success:
                logger.info(f"✅ 图片上传成功 [{self.provider.value}]: {result.public_url}")
            else:
                logger.error(f"❌ 图片上传失败 [{self.provider.value}]: {result.error}")

        except Exception as e:
            result.error = str(e)
            logger.error(f"上传异常: {e}")

        return result


# 配置示例
EXAMPLE_CONFIGS = {
    "github": {
        "github_user": "cxb17654785054-source",
        "repo_name": "ozon-product-images",
        "branch": "main"
    },

    "aliyun_oss": {
        "access_key_id": "LTAI5t...",
        "access_key_secret": "abc123...",
        "bucket_name": "ozon-product-images",
        "endpoint": "oss-cn-shenzhen.aliyuncs.com",
        "domain": "cdn.yourdomain.com"  # 可选
    },

    "imgbb": {
        "api_key": "your_imgbb_api_key"  # 需要注册获取
    },

    "smms": {
        "api_token": "your_smms_api_token"  # 需要注册获取
    },

    "local_http": {
        "port": 8000,
        "image_dir": "product-images"
    }
}


if __name__ == "__main__":
    print("支持的图床提供商：")
    for provider in ImageHostProvider:
        print(f"  - {provider.value}")

    print("\n配置示例：")
    for provider, config in EXAMPLE_CONFIGS.items():
        print(f"\n[{provider}]")
        for key, value in config.items():
            print(f"  {key}: {value}")