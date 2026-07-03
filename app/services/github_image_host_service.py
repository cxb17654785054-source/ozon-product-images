# -*- coding: utf-8 -*-
"""
GitHub Image Host Service - 使用GitHub作为图床

功能：
1. 将处理后的商品图片推送到GitHub仓库
2. 生成公网可访问的Raw URL
3. 支持按商品ID组织图片目录
4. 自动提交和推送

Usage:
    service = GitHubImageHostService()
    public_url = await service.upload_image(
        local_path="data/test.jpg",
        product_id=123,
        image_type="main"
    )
    # 返回: https://raw.githubusercontent.com/用户名/仓库名/main/images/123/main.jpg
"""
import subprocess
import logging
from pathlib import Path
from typing import Optional, List
from dataclasses import dataclass
import shutil
import hashlib
from datetime import datetime

logger = logging.getLogger("services.github_image_host")


@dataclass
class GitHubHostResult:
    """上传结果"""
    success: bool = False
    public_url: Optional[str] = None
    github_path: Optional[str] = None
    error: Optional[str] = None


class GitHubImageHostService:
    """GitHub图床服务"""

    def __init__(
        self,
        repo_root: str = None,
        github_user: str = "cxb17654785054-source",
        repo_name: str = "ozon-product-images",
        branch: str = "main",
        image_dir: str = "product-images"
    ):
        """
        初始化

        Args:
            repo_root: 本地仓库根目录（默认自动检测）
            github_user: GitHub用户名
            repo_name: 仓库名
            branch: 分支名
            image_dir: 图片存储目录名
        """
        self.repo_root = Path(repo_root) if repo_root else Path.cwd()
        self.github_user = github_user
        self.repo_name = repo_name
        self.branch = branch
        self.image_dir = image_dir

        # GitHub Raw URL模板
        self.raw_url_template = (
            f"https://raw.githubusercontent.com/{github_user}/{repo_name}/{branch}/{image_dir}"
        )

        logger.info(f"GitHub图床服务初始化: {github_user}/{repo_name}")

    async def upload_image(
        self,
        local_path: str,
        product_id: int,
        image_type: str = "main",
        filename: Optional[str] = None
    ) -> GitHubHostResult:
        """
        上传单张图片到GitHub

        Args:
            local_path: 本地图片路径
            product_id: 商品ID
            image_type: 图片类型（main/detail/translated等）
            filename: 自定义文件名（可选）

        Returns:
            GitHubHostResult
        """
        result = GitHubHostResult()

        try:
            local_file = Path(local_path)
            if not local_file.exists():
                result.error = f"本地文件不存在: {local_path}"
                logger.error(result.error)
                return result

            # 构建GitHub路径
            if not filename:
                # 使用时间戳+哈希避免重名
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                file_hash = hashlib.md5(local_file.read_bytes()).hexdigest()[:8]
                ext = local_file.suffix
                filename = f"{image_type}_{timestamp}_{file_hash}{ext}"

            github_path = self.repo_root / self.image_dir / str(product_id) / filename
            github_path.parent.mkdir(parents=True, exist_ok=True)

            # 复制文件
            shutil.copy2(local_file, github_path)
            logger.info(f"复制文件: {local_path} -> {github_path}")

            # 提交到Git
            relative_path = github_path.relative_to(self.repo_root)
            commit_msg = f"feat: add product image {product_id}/{filename}"

            success = await self._git_add_commit_push(
                files=[str(relative_path)],
                message=commit_msg
            )

            if success:
                # 生成公网URL
                public_url = f"{self.raw_url_template}/{product_id}/{filename}"
                result.success = True
                result.public_url = public_url
                result.github_path = str(github_path)
                logger.info(f"✅ 图片上传成功: {public_url}")
            else:
                result.error = "Git提交失败"

        except Exception as e:
            result.error = str(e)
            logger.error(f"上传失败: {e}")

        return result

    async def upload_images_batch(
        self,
        local_paths: List[str],
        product_id: int,
        image_type: str = "detail"
    ) -> List[GitHubHostResult]:
        """
        批量上传图片

        Args:
            local_paths: 本地图片路径列表
            product_id: 商品ID
            image_type: 图片类型

        Returns:
            结果列表
        """
        results = []

        for idx, local_path in enumerate(local_paths):
            result = await self.upload_image(
                local_path=local_path,
                product_id=product_id,
                image_type=f"{image_type}_{idx+1}"
            )
            results.append(result)

        return results

    async def _git_add_commit_push(
        self,
        files: List[str],
        message: str
    ) -> bool:
        """
        Git添加、提交、推送

        Args:
            files: 文件路径列表（相对于仓库根目录）
            message: 提交消息

        Returns:
            是否成功
        """
        try:
            # 切换到仓库目录
            import os
            os.chdir(self.repo_root)

            # 1. git add
            for file in files:
                add_cmd = ["git", "add", file]
                logger.debug(f"执行: {' '.join(add_cmd)}")
                result = subprocess.run(add_cmd, capture_output=True, text=True)
                if result.returncode != 0:
                    logger.error(f"git add失败: {result.stderr}")
                    return False

            # 2. git commit
            commit_cmd = ["git", "commit", "-m", message]
            logger.debug(f"执行: {' '.join(commit_cmd)}")
            result = subprocess.run(commit_cmd, capture_output=True, text=True)
            if result.returncode != 0:
                # 可能是没有变更，不算错误
                if "nothing to commit" in result.stdout:
                    logger.info("没有变更需要提交")
                    return True
                logger.error(f"git commit失败: {result.stderr}")
                return False

            # 3. git push
            push_cmd = ["git", "push", "origin", self.branch]
            logger.debug(f"执行: {' '.join(push_cmd)}")
            result = subprocess.run(push_cmd, capture_output=True, text=True, timeout=60)
            if result.returncode != 0:
                logger.error(f"git push失败: {result.stderr}")
                logger.error(f"可能需要先设置上游分支: git push -u origin {self.branch}")
                return False

            logger.info(f"✅ Git提交成功: {message}")
            return True

        except subprocess.TimeoutExpired:
            logger.error("Git推送超时")
            return False
        except Exception as e:
            logger.error(f"Git操作失败: {e}")
            return False

    def get_public_url(self, product_id: int, filename: str) -> str:
        """
        生成公网URL（不上传）

        Args:
            product_id: 商品ID
            filename: 文件名

        Returns:
            公网URL
        """
        return f"{self.raw_url_template}/{product_id}/{filename}"
