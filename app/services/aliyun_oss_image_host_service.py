# -*- coding: utf-8 -*-
"""
Aliyun OSS Image Host Service - 使用阿里云OSS作为图床

优点：
- 国内访问速度快
- 稳定性高
- 按量付费（很便宜）
- 官方SDK支持

价格：
- 存储：0.12元/GB/月
- 流量：0.5元/GB（CDN加速后更便宜）

Usage:
    service = AliyunOSSImageHostService(
        access_key_id="your_key",
        access_key_secret="your_secret",
        bucket_name="your_bucket",
        endpoint="oss-cn-shenzhen.aliyuncs.com"
    )

    public_url = await service.upload_image(
        local_path="data/test.jpg",
        object_name="products/123/main.jpg"
    )
"""
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
from datetime import datetime
import hashlib

logger = logging.getLogger("services.aliyun_oss_image_host")


@dataclass
class OSSResult:
    """上传结果"""
    success: bool = False
    public_url: Optional[str] = None
    object_name: Optional[str] = None
    error: Optional[str] = None


class AliyunOSSImageHostService:
    """阿里云OSS图床服务"""

    def __init__(
        self,
        access_key_id: str,
        access_key_secret: str,
        bucket_name: str,
        endpoint: str = "oss-cn-shenzhen.aliyuncs.com",
        domain: Optional[str] = None
    ):
        """
        初始化

        Args:
            access_key_id: 阿里云AccessKey ID
            access_key_secret: 阿里云AccessKey Secret
            bucket_name: OSS Bucket名称
            endpoint: OSS Endpoint（如：oss-cn-shenzhen.aliyuncs.com）
            domain: 自定义域名（可选，如果配置了CDN加速域名）
        """
        self.access_key_id = access_key_id
        self.access_key_secret = access_key_secret
        self.bucket_name = bucket_name
        self.endpoint = endpoint
        self.domain = domain

        # OSS客户端（延迟初始化）
        self._bucket = None

        logger.info(f"阿里云OSS图床服务初始化: {bucket_name}")

    def _init_oss_client(self):
        """初始化OSS客户端"""
        if self._bucket is not None:
            return

        try:
            import oss2

            # 创建Bucket实例
            auth = oss2.Auth(self.access_key_id, self.access_key_secret)
            self._bucket = oss2.Bucket(auth, self.endpoint, self.bucket_name)

            logger.info("OSS客户端初始化成功")

        except ImportError:
            raise ImportError("请安装oss2: pip install oss2")
        except Exception as e:
            logger.error(f"OSS客户端初始化失败: {e}")
            raise

    async def upload_image(
        self,
        local_path: str,
        object_name: Optional[str] = None,
        product_id: Optional[int] = None,
        image_type: str = "main"
    ) -> OSSResult:
        """
        上传图片到OSS

        Args:
            local_path: 本地图片路径
            object_name: OSS对象名称（可选，自动生成）
            product_id: 商品ID（用于自动生成object_name）
            image_type: 图片类型（main/detail等）

        Returns:
            OSSResult
        """
        result = OSSResult()

        try:
            # 初始化客户端
            self._init_oss_client()

            local_file = Path(local_path)
            if not local_file.exists():
                result.error = f"本地文件不存在: {local_path}"
                logger.error(result.error)
                return result

            # 生成object_name
            if not object_name:
                if product_id:
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    file_hash = hashlib.md5(local_file.read_bytes()).hexdigest()[:8]
                    ext = local_file.suffix
                    object_name = f"ozon-products/{product_id}/{image_type}_{timestamp}_{file_hash}{ext}"
                else:
                    object_name = f"images/{local_file.name}"

            logger.info(f"上传图片: {local_path} -> {object_name}")

            # 上传文件
            self._bucket.put_object_from_file(object_name, str(local_file))

            # 生成公网URL
            if self.domain:
                # 使用自定义域名
                public_url = f"https://{self.domain}/{object_name}"
            else:
                # 使用OSS默认域名
                public_url = f"https://{self.bucket_name}.{self.endpoint}/{object_name}"

            result.success = True
            result.public_url = public_url
            result.object_name = object_name

            logger.info(f"✅ 上传成功: {public_url}")

        except Exception as e:
            result.error = str(e)
            logger.error(f"上传失败: {e}")

        return result

    def generate_presigned_url(
        self,
        object_name: str,
        expires: int = 3600
    ) -> str:
        """
        生成临时访问URL（带签名）

        Args:
            object_name: OSS对象名称
            expires: 过期时间（秒）

        Returns:
            临时URL
        """
        self._init_oss_client()

        url = self._bucket.sign_url('GET', object_name, expires)
        return url


# 配置说明
CONFIG_HELP = """
## 阿里云OSS配置步骤

### 1. 创建OSS Bucket
1. 登录阿里云控制台：https://oss.console.aliyun.com/
2. 创建Bucket：
   - Bucket名称：自定义（如：ozon-product-images）
   - 地域：选择离你近的地域（如：深圳）
   - 存储类型：标准存储
   - 读写权限：公共读

### 2. 获取AccessKey
1. 访问：https://ram.console.aliyun.com/manage/ak
2. 创建AccessKey
3. 记录AccessKey ID和AccessKey Secret

### 3. 配置CDN加速（可选）
1. 在OSS Bucket设置中绑定自定义域名
2. 配置CDN加速
3. 更新domain参数

### 4. 费用估算
- 存储：0.12元/GB/月
- 流量：0.5元/GB
- 1000张图片（每张500KB）≈ 0.06元/月存储费用
- 1000次访问 ≈ 0.5元流量费用
- **月费用约1元左右**

### 5. 配置示例
```python
service = AliyunOSSImageHostService(
    access_key_id="LTAI5t...",
    access_key_secret="abc123...",
    bucket_name="ozon-product-images",
    endpoint="oss-cn-shenzhen.aliyuncs.com",
    domain="cdn.yourdomain.com"  # 可选
)
```
"""


if __name__ == "__main__":
    print(CONFIG_HELP)
