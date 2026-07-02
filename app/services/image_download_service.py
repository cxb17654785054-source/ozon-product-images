# -*- coding: utf-8 -*-
"""Image Download Service - 图片下载服务

解决阿里CDN防盗链问题，下载图片到本地。

功能：
- 绕过阿里CDN防盗链（伪造Referer）
- 支持批量下载（并发控制）
- 自动重试机制
- 本地保存

Usage:
    service = ImageDownloadService()
    data = await service.download_image("https://cbu01.alicdn.com/img/...")
    service.save_image(data, "output.jpg")
"""
from __future__ import annotations

import logging
import httpx
from pathlib import Path
from typing import Optional, Dict, List
from dataclasses import dataclass

logger = logging.getLogger("services.image_download")


@dataclass
class DownloadResult:
    """下载结果"""
    url: str
    success: bool
    data: Optional[bytes] = None
    error: Optional[str] = None
    file_size: int = 0


class ImageDownloadService:
    """图片下载服务 - 绕过阿里CDN防盗链"""
    
    def __init__(self, timeout: float = 30.0, max_retries: int = 3):
        self.timeout = timeout
        self.max_retries = max_retries
        
        # 阿里CDN需要的请求头（绕过防盗链）
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "image/webp,image/apng,image/*,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": "https://www.1688.com/",  # 伪造来源
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
        }
    
    async def download_image(self, url: str) -> Optional[bytes]:
        """
        从URL下载图片（支持阿里CDN）
        
        Args:
            url: 图片URL
        
        Returns:
            图片二进制数据，失败返回None
        """
        for attempt in range(1, self.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.get(
                        url, 
                        headers=self.headers,
                        follow_redirects=True
                    )
                    
                    if response.status_code == 200:
                        logger.info(f"下载成功: {url[:60]}... ({len(response.content)} bytes)")
                        return response.content
                    else:
                        logger.warning(f"下载失败 (attempt {attempt}/{self.max_retries}): {url[:60]}..., status={response.status_code}")
                        
            except Exception as e:
                logger.error(f"下载异常 (attempt {attempt}/{self.max_retries}): {url[:60]}..., error={e}")
                
                if attempt < self.max_retries:
                    import asyncio
                    await asyncio.sleep(2 * attempt)
        
        return None
    
    async def batch_download(
        self, 
        urls: List[str],
        max_concurrent: int = 5
    ) -> Dict[str, Optional[bytes]]:
        """
        批量下载图片
        
        Args:
            urls: 图片URL列表
            max_concurrent: 最大并发数
        
        Returns:
            {url: image_data} 字典
        """
        import asyncio
        
        results = {}
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def download_with_semaphore(url: str):
            async with semaphore:
                data = await self.download_image(url)
                return url, data
        
        tasks = [download_with_semaphore(url) for url in urls]
        completed = await asyncio.gather(*tasks, return_exceptions=True)
        
        for result in completed:
            if isinstance(result, Exception):
                logger.error(f"批量下载任务失败: {result}")
                continue
            
            url, data = result
            results[url] = data
        
        logger.info(f"批量下载完成: {len(results)}/{len(urls)} 张图片")
        return results
    
    def save_image(self, data: bytes, output_path: str) -> bool:
        """
        保存图片到本地
        
        Args:
            data: 图片数据
            output_path: 输出路径
        
        Returns:
            是否成功
        """
        try:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            Path(output_path).write_bytes(data)
            logger.info(f"保存成功: {output_path} ({len(data)} bytes)")
            return True
        except Exception as e:
            logger.error(f"保存失败: {output_path}, error={e}")
            return False
