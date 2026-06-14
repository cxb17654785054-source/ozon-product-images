# -*- coding: utf-8 -*-
"""
Ozon 类目动态匹配引擎
搬运自 Desktop/s/_engine.js 的 matchCategoryDynamic()

用法:
    from app.services.cat_match import match_category_dynamic, find_cat_path_names
"""

import re
import logging
from typing import Optional, List, Dict

logger = logging.getLogger("cat_match")

# 延迟导入 ozon_dict_data
_dict_data = None


def _get_dict():
    global _dict_data
    if _dict_data is None:
        try:
            from app.services.ozon_dict_data import (
                CN_RU_CATEGORY_MAP,
                stem_match,
                normalize_ru,
                translate_sku_prop,
            )
            _dict_data = {
                'CN_RU_CATEGORY_MAP': CN_RU_CATEGORY_MAP,
                'stem_match': stem_match,
                'normalize_ru': normalize_ru,
                'translate_sku_prop': translate_sku_prop,
            }
        except Exception:
            _dict_data = {}
    return _dict_data


def _translate_baidu_fallback(text: str) -> Optional[str]:
    """尝试用百度翻译翻译中文关键词（同步调用）"""
    try:
        from app.services.translate_sync import translate_baidu
        return translate_baidu(text)
    except Exception:
        return None


def match_category_dynamic(
    title: str,
    cat_hint: str = '',
    category_tree: Optional[List[Dict]] = None,
) -> Optional[Dict]:
    """动态类目匹配：中文关键词 → 同义词 → 俄语词干匹配 → Ozon类目树评分

    Args:
        title: 1688 中文标题
        cat_hint: 俄语类目提示（可选）
        category_tree: Ozon 类目树（从 ozon_api 获取）。如果为 None，尝试从缓存加载

    Returns:
        {desc_cat_id, type_id, type_name} | None
    """
    dd = _get_dict()
    if not dd:
        return None
    CN_RU_CATEGORY_MAP = dd['CN_RU_CATEGORY_MAP']
    stem_match_fn = dd['stem_match']
    normalize_ru_fn = dd['normalize_ru']

    if not category_tree:
        return None

    # === Step 1: 收集俄语 token ===
    tokens = set()
    token_lemmas = {}  # token → lemma

    if cat_hint:
        for t in re.split(r'[\s,;]+', normalize_ru_fn(cat_hint)):
            if len(t) > 1:
                tokens.add(t)
                token_lemmas[t] = cat_hint

    # 从中文标题通过同义词组翻译
    title_lower = title.lower()
    sorted_cn = sorted(CN_RU_CATEGORY_MAP.keys(), key=len, reverse=True)
    for cn in sorted_cn:
        if cn.lower() in title_lower:
            ru = CN_RU_CATEGORY_MAP[cn]
            for t in re.split(r'[\s-]+', normalize_ru_fn(ru)):
                if len(t) > 1:
                    tokens.add(t)
                    token_lemmas[t] = ru

    # 如果 tokens 中还有中文，用百度翻译
    has_chinese = any(bool(re.search(r'[一-鿟]', t)) for t in tokens)
    has_no_russian = not any(bool(re.search(r'[а-яА-ЯёЁ]', t)) for t in tokens)

    if has_chinese or has_no_russian:
        chinese_tokens = [t for t in tokens if re.search(r'[一-鿟]', t)]
        for ct in chinese_tokens:
            tokens.discard(ct)

        texts_to_translate = []
        if cat_hint and re.search(r'[一-鿟]', cat_hint):
            texts_to_translate.append(cat_hint)
        if title and re.search(r'[一-鿟]', title) and title != cat_hint:
            texts_to_translate.append(title[:50])

        for txt in texts_to_translate:
            try:
                ru = _translate_baidu_fallback(txt)
                if ru:
                    logger.info(f"[CatMatch] 翻译: {txt[:20]} → {ru[:30]}")
                    for t in re.split(r'[\s,;\-]+', normalize_ru_fn(ru)):
                        if len(t) > 1:
                            tokens.add(t)
                            token_lemmas[t] = ru
            except Exception:
                pass

    token_arr = list(tokens)
    if not token_arr:
        return None

    # === Step 2: 遍历类目树评分 ===
    best = None
    best_score = 0
    best_desc_cat_id = None

    for cat in category_tree:
        if not isinstance(cat, dict):
            continue
        children = cat.get('children')
        if not children:
            continue
        cat_name = normalize_ru_fn(cat.get('category_name', ''))

        for child in children:
            if not isinstance(child, dict):
                continue
            grand_children = child.get('children')
            if not grand_children:
                continue
            child_name = normalize_ru_fn(child.get('category_name', ''))
            child_desc_cat_id = child.get('description_category_id')

            for gc in grand_children:
                type_name = normalize_ru_fn(gc.get('type_name', ''))
                full_path = f"{cat_name} {child_name} {type_name}"
                score = 0.0

                for t in token_arr:
                    if stem_match_fn(full_path, t):
                        score += 1
                    if stem_match_fn(cat_name, t):
                        score += 2
                    if stem_match_fn(type_name, t) and 'для ' not in type_name:
                        score += 2
                    if 'для ' in type_name:
                        score -= 1

                if score > 0 and 'для ' not in full_path:
                    score += 0.5
                if score > 0 and len(type_name) > 0:
                    score += max(0, (20 - len(type_name)) * 0.1)

                if score > best_score:
                    best_score = score
                    best = gc
                    best_desc_cat_id = child_desc_cat_id

    # === Step 3: 置信度反馈 ===
    if best_score >= 6:
        confidence = '✅'
    elif best_score >= 3:
        confidence = '⚠️'
    else:
        confidence = '❌'
    if best:
        logger.info(
            f"[Match] {confidence} score={best_score:.1f} → "
            f"{best.get('type_name', '')} "
            f"(type_id={best.get('type_id')}, desc_cat={best_desc_cat_id})"
        )
    if best_score < 1:
        return None
    if best:
        return {
            'desc_cat_id': best_desc_cat_id,
            'type_id': best.get('type_id'),
            'type_name': best.get('type_name', ''),
        }
    return None


def find_cat_path_names(
    tree: List[Dict],
    target_desc_cat_id: int,
    target_type_id: int,
) -> List[str]:
    """在类目树中查找目标类目的完整路径 [L0_name, L1_name, ...]"""
    result = []

    def dfs(nodes, path):
        if not nodes:
            return False
        for node in nodes:
            current_path = path + [node.get('category_name', '')]
            if node.get('description_category_id') == target_desc_cat_id:
                result.extend(current_path)
                return True
            children = node.get('children')
            if children and dfs(children, current_path):
                return True
        return False

    dfs(tree, [])
    return result
