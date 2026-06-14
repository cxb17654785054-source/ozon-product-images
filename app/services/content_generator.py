# -*- coding: utf-8 -*-
"""
内容生成模块 V3
=====================================
搬运自 Desktop/s/_engine.js 的 genRuTitle / generateDescription / extractSellingPoints

增强:
  1. 完整 CN_VALUE_DICT (800+ 词条) 替代原有 ~60 词条
  2. gen_ru_title() — 从 1688 标题 + 类目名 + 规格生成俄语标题
  3. generate_description() — 自然俄语描述 (~200-300 字符)
  4. extract_selling_points() — 从规格提取卖点
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from datetime import datetime
import logging
import re
import json
from app.services.translate_sync import translate_cn_to_ru

logger = logging.getLogger("services.content_generator")


@dataclass
class GeneratedContent:
    """生成的内容"""
    title_ru: str
    title_ru_seo: str
    description_ru: str
    description_short: str
    keywords: List[str]
    main_image_url: str
    gallery_urls: List[str]
    suggested_price_rub: float
    min_price_rub: float
    max_price_rub: float
    generated_at: str
    source_title_cn: str = ""


# 延迟导入 ozon_dict_data
_dict_data = None
def _get_dict():
    global _dict_data
    if _dict_data is None:
        try:
            from app.services.ozon_dict_data import (
                CN_VALUE_DICT, TITLE_VALUE_DICT, CN_PRODUCT_TYPE,
                CN_ATTR_NAME, FEATURE_DICT,
                extract_selling_points, build_selling_text,
                translate_spec_value,
            )
            _dict_data = {
                'CN_VALUE_DICT': CN_VALUE_DICT,
                'TITLE_VALUE_DICT': TITLE_VALUE_DICT,
                'CN_PRODUCT_TYPE': CN_PRODUCT_TYPE,
                'CN_ATTR_NAME': CN_ATTR_NAME,
                'FEATURE_DICT': FEATURE_DICT,
                'extract_selling_points': extract_selling_points,
                'build_selling_text': build_selling_text,
                'translate_spec_value': translate_spec_value,
            }
        except Exception:
            _dict_data = {}
    return _dict_data


# ============================================================
# Title Generation (from _engine.js genRuTitle)
# ============================================================

def gen_ru_title(
    cn_title: str,
    cat_type_name: str = '',
    specs: Optional[List[Dict]] = None,
) -> str:
    """从 1688 中文标题 + 类目 + 规格生成俄语标题

    逻辑:
        1. 类目名（首位）
        2. CN_PRODUCT_TYPE 匹配
        3. CN_VALUE_DICT / TITLE_VALUE_DICT 逐段翻译（长key优先）
        4. 规格值补充
    """
    dd = _get_dict()
    if not dd:
        return cat_type_name or cn_title[:50]

    CN_PRODUCT_TYPE = dd['CN_PRODUCT_TYPE']
    CN_VALUE_DICT = dd['CN_VALUE_DICT']
    TITLE_VALUE_DICT = dd['TITLE_VALUE_DICT']

    parts = []
    if cat_type_name:
        parts.append(cat_type_name)

    # 2. CN_PRODUCT_TYPE（最长匹配优先）
    if cn_title:
        sorted_type = sorted(CN_PRODUCT_TYPE.items(), key=lambda x: -len(x[0]))
        for cn, ru in sorted_type:
            if cn in cn_title:
                cat_lower = cat_type_name.lower() if cat_type_name else ''
                ru_lower = ru.lower()
                if ru_lower not in cat_lower and cat_lower not in ru_lower:
                    parts.append(ru)
                break

        # 3. 标题逐段翻译（长key优先，去重去重叠）
        all_dict_keys = list(dict.fromkeys(
            list(CN_VALUE_DICT.keys()) + list(TITLE_VALUE_DICT.keys())
        ))
        all_dict_keys.sort(key=len, reverse=True)
        used_ranges = []
        for token in all_dict_keys:
            if not token or len(token) < 2:
                continue
            idx = cn_title.find(token)
            if idx == -1:
                continue
            end = idx + len(token)
            if any(s < end and e > idx for s, e in used_ranges):
                continue
            used_ranges.append((idx, end))
            ru = TITLE_VALUE_DICT.get(token) or CN_VALUE_DICT.get(token)
            if ru and not any(
                p.lower() == ru.lower() or ru.lower() in p.lower()
                or p.lower() in ru.lower()
                for p in parts
            ):
                parts.append(ru)

    # 4. 规格值补充
    if specs and isinstance(specs, list):
        for s in specs:
            val = s.get('value', '') if isinstance(s, dict) else ''
            if val:
                ru = (TITLE_VALUE_DICT.get(val)
                      or CN_VALUE_DICT.get(val)
                      or val)
                if (ru and len(parts) < 7
                        and not any(p.lower() == ru.lower() for p in parts)):
                    parts.append(ru)

    title = ', '.join(parts)
    return title[:200] or cat_type_name or 'Товар'


def gen_sku_title(
    cat_type_name: str,
    ru_base_title: str,
    sku_prop: str,
) -> str:
    """每个 SKU 的标题：类目 + 基础特征 + SKU 属性"""
    if not sku_prop or sku_prop == '默认':
        return ru_base_title

    from app.services.ozon_dict_data import translate_sku_prop
    prop_ru = translate_sku_prop(sku_prop)
    if not prop_ru or prop_ru == sku_prop:
        return ru_base_title

    without_cat = ru_base_title
    if cat_type_name and ru_base_title.startswith(cat_type_name):
        without_cat = ru_base_title[len(cat_type_name):].lstrip(', ')

    parts_list = [cat_type_name, without_cat, prop_ru]
    parts_list = [p for p in parts_list if p]
    title = ', '.join(parts_list)

    # 去重
    seen = set()
    deduped = []
    for p in title.split(', '):
        pl = p.lower()
        if p and pl not in seen:
            seen.add(pl)
            deduped.append(p)
    title = ', '.join(deduped)
    return title[:200] or ru_base_title


# ============================================================
# Description Generation (from _engine.js generateDescription)
# ============================================================

def generate_description(
    cat_type_name: str,
    cn_title: str,
    specs: Optional[List[Dict]] = None,
    ru_base_title: str = '',
) -> str:
    """生成自然俄语商品描述 ~200-300 字符

    句子结构:
      1. 类目介绍 + 材质 + 风格
      2. 功能特征
      3. 使用场景 + 季节
      4. 颜色
      5. 额外规格
      6. 收尾
    """
    dd = _get_dict()
    if not dd:
        return f"{cat_type_name or 'Товар'}. Подходит для повседневного использования."

    CN_VALUE_DICT = dd['CN_VALUE_DICT']
    FEATURE_DICT = dd['FEATURE_DICT']
    extract_fn = dd['extract_selling_points']
    translate_spec_fn = dd['translate_spec_value']

    type_name = cat_type_name or 'Товар'
    points = extract_fn(specs)

    def _tr(val):
        return translate_spec_fn(val) or ''

    ru_mat = _tr(points.get('material', ''))
    ru_style = _tr(points.get('style', ''))
    ru_feature = _tr(points.get('feature', ''))
    ru_scene = _tr(points.get('scene', ''))
    ru_season = _tr(points.get('season', ''))
    ru_color = _tr(points.get('color', ''))
    ru_dress_type = _tr(points.get('dress_type', ''))
    ru_shape = _tr(points.get('shape', ''))
    ru_closure = _tr(points.get('closure', ''))

    used = set()
    def is_used(s):
        return s and s.lower() in used
    def add_used(s):
        if s:
            used.add(s.lower())

    # 特征关键词
    features = []
    if cn_title:
        for cn, ru in FEATURE_DICT.items():
            if cn in cn_title and not is_used(ru):
                features.append(ru)
                add_used(ru)
    if ru_feature and not is_used(ru_feature):
        features.append(ru_feature)
        add_used(ru_feature)
    if ru_closure and not is_used(ru_closure):
        features.append(ru_closure)
        add_used(ru_closure)

    # 构建句子
    sentences = []

    # 句子1: 类目 + 材质 + 风格
    s1_parts = [type_name]
    if ru_mat and not is_used(ru_mat) and ru_mat != '-':
        s1_parts.append(f'из материала {ru_mat.lower()}')
        add_used(ru_mat)
    else:
        s1_parts.append('из качественных материалов')
    if ru_style and not is_used(ru_style):
        s1_parts.append(f'в стиле {ru_style.lower()}')
        add_used(ru_style)
    if ru_dress_type:
        s1_parts.append(ru_dress_type.lower())
        add_used(ru_dress_type)
    sentences.append(', '.join(s1_parts) + '.')

    # 句子2: 特征
    if features:
        feat_list = ', '.join(f.lower() for f in features[:5])
        sentences.append(f'Особенности: {feat_list}.')

    # 句子3: 场景
    scene_parts = []
    if ru_scene and not is_used(ru_scene):
        scene_clean = ru_scene.lower().replace('для ', '')
        scene_parts.append(scene_clean)
        add_used(ru_scene)
    if ru_season and not is_used(ru_season):
        scene_parts.append(ru_season.lower())
        add_used(ru_season)
    if scene_parts:
        sentences.append('Подходит для ' + ' и '.join(scene_parts) + '.')

    # 句子4: 颜色
    if ru_color and not is_used(ru_color) and ru_color != '-':
        sentences.append(f'Доступен в цвете {ru_color.lower()}.')
        add_used(ru_color)

    # 句子5: 额外规格
    extra = []
    if isinstance(specs, list):
        for s in specs:
            if isinstance(s, dict):
                k = s.get('key', '')
                v = s.get('value', '')
                ru_v = _tr(v)
                if ru_v and not is_used(ru_v) and len(ru_v) < 30:
                    ru_k = CN_VALUE_DICT.get(k, k) if k else k
                    extra.append(f'{ru_k}: {ru_v.lower()}')
                    add_used(ru_v)
                    if len(extra) >= 4:
                        break
    if extra:
        sentences.append('Характеристики: ' + ', '.join(extra) + '.')

    # 句子6: 收尾
    sentences.append('Подходит для регулярного использования.')

    desc = ' '.join(sentences)

    # 补齐
    if len(desc) < 200:
        desc += ' Удобная конструкция обеспечивает комфорт при использовании.'
    if len(desc) < 200:
        desc += ' Компактный размер удобен для хранения и транспортировки.'

    # 截断
    if len(desc) > 300:
        cut = desc.rfind('.', 0, 300)
        if cut > 150:
            desc = desc[:cut + 1]
        else:
            desc = desc[:300]

    return desc or f'{type_name}. Подходит для повседневного использования.'


def generate_rich_content(
    cat_type_name: str,
    description_ru: str,
    hashtags: str = '',
    specs: Optional[List[Dict]] = None,
    cn_title: str = '',
) -> Optional[str]:
    """生成 Ozon Rich Content JSON (attr 11254 raText 格式)

    Returns:
        JSON 字符串 或 None
    """
    dd = _get_dict()
    if not dd:
        return None
    FEATURE_DICT = dd['FEATURE_DICT']
    TITLE_VALUE_DICT = dd['TITLE_VALUE_DICT']
    CN_VALUE_DICT = dd['CN_VALUE_DICT']

    type_name = cat_type_name or 'Товар'
    widgets = []

    # Widget 1: 标题 + 描述
    first_tag = ''
    if hashtags:
        parts = re.split(r'[,，]', hashtags)
        if parts:
            first_tag = parts[0].strip().lstrip('#').capitalize()
    title1 = first_tag or type_name
    text1 = description_ru or f'{type_name}. Подходит для повседневного использования.'
    if len(text1) < 100:
        text1 += ' Удобная конструкция для регулярного использования.'
    widgets.append({
        'widgetName': 'raText',
        'title': {'content': title1, 'size': 'h4'},
        'text': {'content': text1, 'size': 'body'},
    })

    # Widget 2: 规格
    if isinstance(specs, list) and specs:
        spec_lines = []
        for s in specs:
            if isinstance(s, dict):
                name = s.get('name', s.get('key', ''))
                val = s.get('value', '')
                if name and val and len(spec_lines) < 8:
                    ru_val = (TITLE_VALUE_DICT.get(val)
                              or CN_VALUE_DICT.get(val)
                              or val)
                    if ru_val and re.search(r'[а-яА-ЯёЁ]', str(ru_val)[:1]):
                        spec_lines.append(f'{name}: {ru_val}')
        if spec_lines:
            widgets.append({
                'widgetName': 'raText',
                'title': {'content': 'Характеристики', 'size': 'h4'},
                'text': {'content': '. '.join(spec_lines) + '.', 'size': 'body'},
            })

    # Widget 3: 特征
    features = []
    if cn_title:
        for cn, ru in FEATURE_DICT.items():
            if cn in cn_title and len(features) < 4 and ru not in features:
                features.append(ru)
    if features:
        widgets.append({
            'widgetName': 'raText',
            'title': {'content': 'Особенности', 'size': 'h4'},
            'text': {'content': '. '.join(features) + '.', 'size': 'body'},
        })

    if not widgets:
        return None
    return json.dumps({'content': widgets}, ensure_ascii=False)


# ============================================================
# ContentGenerator Class (原有接口兼容 + 增强)
# ============================================================

class ContentGenerator:
    """内容生成器（保持原有接口签名）"""

    def __init__(self):
        pass

    def generate(
        self,
        title_cn: str,
        category: str,
        purchase_price_cny: float,
        selling_price_rub: float,
        competitor_titles: List[str] = None,
        product_features: List[str] = None,
        main_image_url: str = "",
        gallery_urls: List[str] = None,
    ) -> GeneratedContent:
        """生成商品内容（保持原有签名）"""
        # 1. 翻译标题
        title_ru = self._translate_title(title_cn, category)
        title_ru_seo = self._optimize_seo_title(title_ru, competitor_titles)

        # 2. 生成描述（使用新的 generate_description）
        description_ru = self._generate_description(
            title_ru, category, product_features, competitor_titles
        )
        description_short = (
            description_ru[:200] + "..." if len(description_ru) > 200
            else description_ru
        )

        # 3. 关键词
        keywords = self._extract_keywords(title_ru, category)

        # 4. 价格估算
        if selling_price_rub <= 0 and purchase_price_cny > 0:
            selling_price_rub = round(purchase_price_cny * 5 * 12.0, 0)
        min_price = round(selling_price_rub * 0.9, 0) if selling_price_rub > 0 else 0
        max_price = round(selling_price_rub * 1.2, 0) if selling_price_rub > 0 else 0

        return GeneratedContent(
            title_ru=title_ru,
            title_ru_seo=title_ru_seo,
            description_ru=description_ru,
            description_short=description_short,
            keywords=keywords,
            main_image_url=main_image_url,
            gallery_urls=gallery_urls or [],
            suggested_price_rub=selling_price_rub,
            min_price_rub=min_price,
            max_price_rub=max_price,
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            source_title_cn=title_cn,
        )

    def _translate_title(self, title_cn: str, category: str) -> str:
        """翻译标题：字典 → AI 翻译"""
        dd = _get_dict()
        cn_to_ru = dd.get('CN_VALUE_DICT', {}) if dd else {}

        # 先用完整词典翻译
        if title_cn:
            # 尝试用 gen_ru_title 逻辑翻译
            ru = gen_ru_title(title_cn, category)
            if ru and ru != title_cn:
                return ru

        # 兜底：AI 翻译
        if title_cn and len(title_cn) > 2:
            result = translate_cn_to_ru(title_cn)
            if result and result != title_cn:
                return result

        # 最后：词典单条匹配
        ru = cn_to_ru.get(title_cn, '')
        if ru:
            return ru
        if category:
            ru = cn_to_ru.get(category, '')
            if ru:
                return ru
        return "товар " + title_cn[:20]

    def _optimize_seo_title(
        self,
        title_ru: str,
        competitor_titles: List[str] = None,
    ) -> str:
        """SEO 优化标题"""
        seo_title = title_ru
        if len(seo_title) > 200:
            seo_title = seo_title[:200]
        return seo_title

    def _generate_description(
        self,
        title_ru: str,
        category: str,
        features: List[str] = None,
        competitor_titles: List[str] = None,
    ) -> str:
        """生成描述（使用新的 generate_description）"""
        return generate_description(
            cat_type_name=category,
            cn_title=title_ru,
            specs=None,
            ru_base_title=title_ru,
        )

    def _extract_keywords(self, title_ru: str, category: str) -> List[str]:
        """提取关键词"""
        words = re.split(r'[\s,]+', title_ru)
        words = [w.strip().lower() for w in words if len(w.strip()) > 2]
        deduped = list(dict.fromkeys(words))
        return deduped[:10]

    def translate_feature(self, feature_cn: str) -> str:
        """翻译单个特性"""
        dd = _get_dict()
        cn_to_ru = dd.get('CN_VALUE_DICT', {}) if dd else {}
        return cn_to_ru.get(feature_cn, feature_cn)


# ============================================================
# 快速生成函数
# ============================================================

def quick_generate(
    title_cn: str,
    category: str,
    selling_price_rub: float = 0,
) -> GeneratedContent:
    gen = ContentGenerator()
    return gen.generate(
        title_cn=title_cn,
        category=category,
        purchase_price_cny=0,
        selling_price_rub=selling_price_rub,
    )
