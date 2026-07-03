# -*- coding: utf-8 -*-
"""
Temporary HTTP Server - 临时HTTP服务器托管图片

适用场景：
- 快速本地测试
- 短期图片托管
- 无需注册任何服务

原理：
- 在本地启动HTTP服务器
- 图片通过本地IP+端口提供公网访问
- 需要公网IP或内网穿透

Usage:
    server = TemporaryHTTPServer(port=8000)
    server.start()

    # 图片URL: http://你的公网IP:8000/images/test.jpg
"""
import threading
import logging
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
from typing import Optional
import socket

logger = logging.getLogger("services.temp_http_server")


class ImageHTTPHandler(SimpleHTTPRequestHandler):
    """自定义HTTP Handler"""

    def __init__(self, *args, directory=None, **kwargs):
        self.directory = directory or Path.cwd()
        super().__init__(*args, directory=str(self.directory), **kwargs)

    def log_message(self, format, *args):
        """自定义日志"""
        logger.info(f"[HTTP] {args[0]}")


class TemporaryHTTPServer:
    """临时HTTP服务器"""

    def __init__(
        self,
        port: int = 8000,
        image_dir: str = "product-images",
        host: str = "0.0.0.0"
    ):
        """
        初始化

        Args:
            port: 端口号
            image_dir: 图片目录
            host: 主机地址（0.0.0.0表示监听所有接口）
        """
        self.port = port
        self.image_dir = Path(image_dir)
        self.host = host

        self._server = None
        self._thread = None
        self._running = False

        logger.info(f"临时HTTP服务器初始化: {host}:{port}")

    def start(self):
        """启动服务器"""
        if self._running:
            logger.warning("服务器已在运行")
            return

        # 创建图片目录
        self.image_dir.mkdir(parents=True, exist_ok=True)

        # 创建HTTP服务器
        self._server = HTTPServer(
            (self.host, self.port),
            lambda *args: ImageHTTPHandler(*args, directory=self.image_dir)
        )

        # 启动线程
        self._thread = threading.Thread(target=self._server.serve_forever)
        self._thread.daemon = True
        self._thread.start()

        self._running = True

        # 获取本机IP
        local_ip = self._get_local_ip()
        public_ip = self._get_public_ip()

        logger.info(f"✅ HTTP服务器启动成功")
        logger.info(f"   本地访问: http://localhost:{self.port}")
        logger.info(f"   局域网访问: http://{local_ip}:{self.port}")

        if public_ip:
            logger.info(f"   公网访问: http://{public_ip}:{self.port}")
            logger.warning("⚠️  公网访问需要配置防火墙或路由器端口转发")
        else:
            logger.warning("⚠️  无法获取公网IP，可能需要内网穿透工具")

    def stop(self):
        """停止服务器"""
        if self._server and self._running:
            self._server.shutdown()
            self._running = False
            logger.info("HTTP服务器已停止")

    def _get_local_ip(self) -> str:
        """获取本机局域网IP"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
            return local_ip
        except Exception:
            return "127.0.0.1"

    def _get_public_ip(self) -> Optional[str]:
        """获取公网IP"""
        try:
            import requests
            response = requests.get("https://api.ipify.org?format=text", timeout=5)
            return response.text.strip()
        except Exception:
            return None

    def get_image_url(self, image_name: str, use_public: bool = False) -> str:
        """
        获取图片URL

        Args:
            image_name: 图片文件名
            use_public: 是否使用公网IP

        Returns:
            图片URL
        """
        if use_public:
            public_ip = self._get_public_ip()
            if public_ip:
                return f"http://{public_ip}:{self.port}/{image_name}"
            else:
                logger.warning("无法获取公网IP，使用局域网IP")
                return f"http://{self._get_local_ip()}:{self.port}/{image_name}"
        else:
            return f"http://{self._get_local_ip()}:{self.port}/{image_name}"

    def copy_image_to_server(self, local_path: str, filename: Optional[str] = None) -> str:
        """
        复制图片到服务器目录

        Args:
            local_path: 本地图片路径
            filename: 目标文件名（可选）

        Returns:
            图片URL
        """
        import shutil

        local_file = Path(local_path)
        if not local_file.exists():
            raise FileNotFoundError(f"图片不存在: {local_path}")

        # 复制文件
        target_name = filename or local_file.name
        target_path = self.image_dir / target_name
        shutil.copy2(local_file, target_path)

        logger.info(f"复制图片: {local_path} -> {target_path}")

        # 返回URL
        return self.get_image_url(target_name)


# 内网穿透方案说明
NAT traversal solutions:

### 方案1: ngrok（推荐）
- 网站：https://ngrok.com/
- 优点：免费、无需配置
- 使用：
  1. 注册ngrok账号
  2. 下载ngrok客户端
  3. 运行：`ngrok http 8000`
  4. 获取公网URL：`https://xxxx.ngrok.io`

### 方案2: frp
- 需要有公网服务器
- 配置稍复杂

### 方案3: Cloudflare Tunnel
- 免费
- 需要Cloudflare账号

### 方案4: localtunnel
- 完全免费
- 无需注册
- 安装：`npm install -g localtunnel`
- 使用：`lt --port 8000`
"""


if __name__ == "__main__":
    print(NAT_TRAVERSAL_HELP)