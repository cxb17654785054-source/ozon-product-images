# -*- coding: utf-8 -*-
"""同步翻译工具 — 三层翻译流水线: 字典 → 百度翻译API → Ollama本地"""

import requests
import logging
import re
import sys
import os
import hashlib
import json
import time
from typing import Optional

logger = logging.getLogger("translate_sync")

# 确保 app 模块可导入
_app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _app_dir not in sys.path:
    sys.path.insert(0, _app_dir)

# 延迟导入 settings
_settings = None
def _get_settings():
    global _settings
    if _settings is None:
        try:
            from app.config import settings as s
            _settings = s
        except Exception:
            pass
    return _settings

# ============================================================
# Tier 0: Dictionary Translation (来自 ozon_dict_data)
# ============================================================

# 延迟导入 ozon_dict_data
_dict_data = None
def _get_dict():
    global _dict_data
    if _dict_data is None:
        try:
            from app.services.ozon_dict_data import (
                CN_VALUE_DICT, TITLE_VALUE_DICT, CN_COLOR_WORDS,
                translate_sku_prop as _tsp,
            )
            _dict_data = {
                'CN_VALUE_DICT': CN_VALUE_DICT,
                'TITLE_VALUE_DICT': TITLE_VALUE_DICT,
                'CN_COLOR_WORDS': CN_COLOR_WORDS,
                '_tsp': _tsp,
            }
        except Exception:
            _dict_data = {}
    return _dict_data

# ============================================================
# Tier 1: MiniMax API Translation (existing)
# ============================================================

def translate_cn_to_ru(text: str) -> str:
    """用 MiniMax API 翻译中文到俄语（原有逻辑）"""
    if not text or len(text) < 3:
        return text
    s = _get_settings()
    if not s or not s.minimax_api_key:
        return text
    try:
        resp = requests.post(
            s.minimax_api_url.rstrip("/") + "/chat/completions",
            headers={
                "Authorization": f"Bearer {s.minimax_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": s.minimax_model or "MiniMax-Text-01",
                "messages": [
                    {"role": "system", "content": (
                        "You are a translator. Translate Chinese to Russian. "
                        "No explanations, no thinking, just the translation."
                    )},
                    {"role": "user", "content": f"Translate: {text}"},
                ],
                "temperature": 0.1,
                "max_tokens": 1000,
            },
            timeout=30,
        )
        if resp.status_code == 200:
            data = resp.json()
            choices = data.get("choices", [])
            if choices:
                content = choices[0].get("message", {}).get("content", "")
                if content:
                    cleaned = re.sub(
                        r'<think>.*?</think>', '', content,
                        flags=re.DOTALL
                    ).strip().strip('"\' ')
                    if len(cleaned) > 3:
                        return cleaned
    except Exception as e:
        logger.warning(f"MiniMax翻译失败: {e}")
    return text


# ============================================================
# Tier 1.5: DS AI Translation (高质量翻译)
# ============================================================

def translate_ds(text: str) -> Optional[str]:
    """DeepSeek AI翻译（高质量，适合电商文案）
    
    优势：
    - 语境理解强（营销文案）
    - 翻译自然（比百度API好）
    - 支持长文本（详情图卖点）
    
    Returns:
        str | None: 翻译结果，失败返回 None 触发兜底
    """
    if not text or text in ('默认', ''):
        return ''
    
    s = _get_settings()
    if not s or not s.ai_api_key:
        return None
    
    try:
        resp = requests.post(
            s.ai_api_url.rstrip("/") + "/chat/completions",
            headers={
                "Authorization": f"Bearer {s.ai_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": s.ai_model or "ds-chat",
                "messages": [
                    {"role": "system", "content": (
                        "You are a professional e-commerce translator. "
                        "Translate Chinese to Russian for product listings on Ozon marketplace. "
                        "Make the translation natural, appealing, and suitable for Russian customers. "
                        "Preserve product features and selling points. "
                        "No explanations, no thinking, just the translation."
                    )},
                    {"role": "user", "content": f"Translate: {text}"},
                ],
                "temperature": 0.3,  # 较低temperature保证翻译准确性
                "max_tokens": 1000,
            },
            timeout=30,
        )
        
        if resp.status_code == 200:
            data = resp.json()
            choices = data.get("choices", [])
            if choices:
                content = choices[0].get("message", {}).get("content", "")
                if content:
                    # 清理思考过程标签
                    cleaned = re.sub(
                        r'༰.*?ր', '', content,
                        flags=re.DOTALL
                    ).strip().strip('"\' ')
                    
                    if len(cleaned) > 2:
                        return cleaned
        
        logger.warning(f"DS翻译失败: HTTP {resp.status_code}")
        return None
        
    except Exception as e:
        logger.warning(f"DS翻译失败: {e}")
        return None


# ============================================================
# Tier 2: Baidu AI Text Translate (大模型文本翻译)
# ============================================================

_BAIDU_APP_ID = None
_BAIDU_SECRET_KEY = None
_baidu_busy = False


def _get_baidu_creds():
    global _BAIDU_APP_ID, _BAIDU_SECRET_KEY
    if _BAIDU_APP_ID is None:
        _BAIDU_APP_ID = os.environ.get('BAIDU_APP_ID', '20260518002614960')
        _BAIDU_SECRET_KEY = os.environ.get(
            'BAIDU_SECRET_KEY',
            '9R_iITV40SGtsI1EpIG1'
        )
    return _BAIDU_APP_ID, _BAIDU_SECRET_KEY


def translate_baidu(text: str) -> Optional[str]:
    """百度AI文本翻译（大模型翻译），电商术语效果好

    Returns:
        str | None: 翻译结果，失败返回 None 触发兜底
    """
    global _baidu_busy
    if not text or text in ('默认', ''):
        return ''

    # 限速: 串行化 + 1 QPS
    while _baidu_busy:
        time.sleep(0.3)
    _baidu_busy = True

    try:
        app_id, secret_key = _get_baidu_creds()
        salt = str(int(time.time() * 1000))
        sign_str = app_id + text + salt + secret_key
        sign = hashlib.md5(sign_str.encode()).hexdigest()

        resp = requests.post(
            'https://fanyi-api.baidu.com/ait/api/aiTextTranslate',
            headers={'Content-Type': 'application/json'},
            json={
                'appid': app_id,
                'from': 'zh',
                'to': 'ru',
                'q': text,
                'salt': salt,
                'sign': sign,
            },
            timeout=15,
        )
        if resp.status_code != 200:
            logger.warning(f"BaiduAI HTTP {resp.status_code}")
            return None

        data = resp.json()
        if data.get('error_code'):
            logger.warning(f"BaiduAI {data['error_code']}: {data.get('error_msg', '')}")
            return None

        ru = (data.get('trans_result', [{}])[0].get('dst', '') or '').strip()
        if not ru or len(ru) < 2:
            return None
        return ru
    except Exception as e:
        logger.warning(f"BaiduAI翻译失败: {e}")
        return None
    finally:
        # ~1 QPS
        time.sleep(1.1)
        _baidu_busy = False


# ============================================================
# Tier 3: Local Ollama Translation (离线兜底)
# ============================================================

_OLLAMA_HOST = None
_OLLAMA_PORT = None
_OLLAMA_MODEL = None


def _get_ollama_config():
    global _OLLAMA_HOST, _OLLAMA_PORT, _OLLAMA_MODEL
    if _OLLAMA_HOST is None:
        _OLLAMA_HOST = os.environ.get('OLLAMA_HOST', '127.0.0.1')
        _OLLAMA_PORT = int(os.environ.get('OLLAMA_PORT', '11434'))
        _OLLAMA_MODEL = os.environ.get('OLLAMA_TRANSLATE_MODEL', 'qwen2.5:7b')
    return _OLLAMA_HOST, _OLLAMA_PORT, _OLLAMA_MODEL


def translate_local_ollama(text: str) -> Optional[str]:
    """本地 Ollama 翻译（离线兜底）

    Returns:
        str | None: 翻译结果，失败返回 None
    """
    if not text or text in ('默认', ''):
        return ''
    host, port, model = _get_ollama_config()
    try:
        resp = requests.post(
            f'http://{host}:{port}/api/generate',
            json={
                'model': model,
                'prompt': (
                    "You are a product translator for an e-commerce platform. "
                    "Translate Chinese product specs to Russian. Rules:\n"
                    "1. Output ONLY Russian text, no other language\n"
                    "2. Keep numbers and dimensions as-is\n"
                    "3. Keep brand names as-is\n\n"
                    f"Chinese: {text}\nRussian:"
                ),
                'stream': False,
                'options': {
                    'temperature': 0.05,
                    'num_predict': 200,
                },
            },
            timeout=30,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        ru = (data.get('response', '') or '').strip()
        # 清理
        ru = re.sub(r'^["\'«]|[\'"»]$', '', ru)
        ru = re.sub(r'^(Russian:|Russian translation:)', '', ru, flags=re.I).strip()
        if not ru or len(ru) < 2:
            return text  # 无法翻译时返回原始文本
        return ru
    except Exception as e:
        logger.warning(f"Ollama翻译失败: {e}")
        return None


# ============================================================
# Tiered Translation: 字典 → Baidu AI → Ollama → 原文
# ============================================================

def translate_sku_to_ru(text: str) -> str:
    """四层翻译流水线: 字典 → DeepSeek AI → Baidu AI → Ollama → 原文

    Args:
        text: 中文文本
    Returns:
        俄语翻译结果
    """
    if not text or text == '默认':
        return ''

    # Tier 0: 字典优先（快速准确）
    dd = _get_dict()
    if dd:
        tsp = dd.get('_tsp')
        if tsp:
            dict_result = tsp(text)
            if dict_result and not re.search(r'[一-龥]', dict_result):
                return dict_result

    # Tier 1: DS AI Translation（新增，高质量）
    ds_result = translate_ds(text)
    if ds_result:
        logger.info(f"DS AI OK: {text[:30]}... → {ds_result[:40]}")
        return ds_result

    # Tier 2: Baidu AI Text Translate
    baidu_result = translate_baidu(text)
    if baidu_result:
        logger.info(f"BaiduAI OK: {text[:30]}... → {baidu_result[:40]}")
        return baidu_result

    # Tier 3: Local Ollama
    ollama_result = translate_local_ollama(text)
    if ollama_result and ollama_result != text:
        logger.info(f"Ollama fallback: {text[:30]}... → {ollama_result[:40]}")
        return ollama_result

    # Tier 4: 返回原文
    logger.info(f"All翻译失败, 保留原文: {text[:30]}")
    return text


def translate_sku_prop(prop: str) -> str:
    """导出 translate_sku_prop 供外部直接调用"""
    dd = _get_dict()
    if dd:
        tsp = dd.get('_tsp')
        if tsp:
            return tsp(prop)
    return prop
