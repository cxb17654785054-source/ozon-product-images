# -*- coding: utf-8 -*-
"""
测试GitHub图床 + Ozon上传完整流程

流程：
1. 下载阿里CDN图片（已有）
2. 上传到GitHub仓库
3. 获取公网URL
4. 上传到Ozon平台
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.ozon_api import OzonAPIClient
from app.services.image_optimization_pipeline import ImageOptimizationPipeline
from app.services.github_image_host_service import GitHubImageHostService
from app.config import settings
import logging

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger("test_github_ozon_upload")


async def test_github_host_only():
    """测试GitHub图床服务单独功能"""
    logger.info("=" * 60)
    logger.info("测试1: GitHub图床服务单独测试")
    logger.info("=" * 60)

    service = GitHubImageHostService()

    # 测试本地图片
    test_image = Path("data/test_real_upload/5330755131/downloaded/image_1.jpg")

    if not test_image.exists():
        logger.error(f"测试图片不存在: {test_image}")
        return False

    logger.info(f"测试图片: {test_image}")

    # 上传到GitHub
    result = await service.upload_image(
        local_path=str(test_image),
        product_id=5330755131,
        image_type="test_main"
    )

    if result.success:
        logger.info(f"✅ GitHub上传成功!")
        logger.info(f"   公网URL: {result.public_url}")
        logger.info(f"   本地路径: {result.github_path}")

        # 验证URL是否可访问
        import httpx
        try:
            resp = await httpx.AsyncClient().get(result.public_url)
            if resp.status_code == 200:
                logger.info(f"✅ URL验证成功（状态码: {resp.status_code}）")
                return True
            else:
                logger.error(f"❌ URL验证失败（状态码: {resp.status_code}）")
                return False
        except Exception as e:
            logger.error(f"❌ URL验证异常: {e}")
            return False
    else:
        logger.error(f"❌ GitHub上传失败: {result.error}")
        return False


async def test_full_pipeline():
    """测试完整流程（下载→GitHub→Ozon）"""
    logger.info("\n" + "=" * 60)
    logger.info("测试2: 完整流程测试（本地 → GitHub → Ozon）")
    logger.info("=" * 60)

    # 初始化Ozon客户端
    ozon_client = OzonAPIClient(
        api_key=settings.ozon_api_key,
        client_id=settings.ozon_client_id
    )

    # 初始化管线
    pipeline = ImageOptimizationPipeline(ozon_client=ozon_client)

    # 测试商品
    product_id = 5330755131

    # 使用已下载的图片路径
    downloaded_dir = Path("data/test_real_upload/5330755131/downloaded")
    local_images = list(downloaded_dir.glob("*.jpg"))

    if not local_images:
        logger.error("没有找到测试图片")
        return False

    logger.info(f"本地图片数量: {len(local_images)}")

    # 模拟完整流程（跳过下载，直接用本地图片）
    result = await pipeline.process_product_images(
        product_id=product_id,
        alicdn_image_urls=[],  # 跳过下载
        enable_translation=False,
        enable_ai_generation=False,
        real_execution=True,
        output_dir="data/test_github_ozon_upload"
    )

    # 手动设置downloaded_images，因为我们跳过了下载步骤
    pipeline.download_service._downloaded_images = [str(img) for img in local_images]

    # 调用上传方法
    upload_result = await pipeline._upload_to_ozon(
        product_id=product_id,
        downloaded_images=[str(img) for img in local_images],
        translated_images=[],
        ai_main_image=None
    )

    logger.info(f"上传结果: {upload_result}")

    if upload_result.get("success"):
        logger.info("✅ 完整流程测试成功!")
        logger.info(f"   GitHub URLs: {upload_result.get('github_urls', [])}")
        logger.info(f"   Ozon URLs: {upload_result.get('ozon_urls', [])}")
        return True
    else:
        logger.error(f"❌ 完整流程测试失败: {upload_result.get('error')}")
        return False


async def main():
    """运行所有测试"""
    logger.info("开始测试GitHub图床 + Ozon上传")

    # 测试1: GitHub图床单独测试
    test1_ok = await test_github_host_only()

    # 测试2: 完整流程测试
    test2_ok = await test_full_pipeline()

    # 总结
    logger.info("\n" + "=" * 60)
    logger.info("测试总结")
    logger.info("=" * 60)
    logger.info(f"GitHub图床单独测试: {'✅ 通过' if test1_ok else '❌ 失败'}")
    logger.info(f"完整流程测试: {'✅ 通过' if test2_ok else '❌ 失败'}")

    if test1_ok and test2_ok:
        logger.info("🎉 所有测试通过！")
    else:
        logger.warning("⚠️  部分测试失败，请检查错误日志")


if __name__ == "__main__":
    asyncio.run(main())