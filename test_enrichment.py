#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Test AI content enrichment integration.
"""
import asyncio
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.models.collected_product import CollectedProduct


def get_product(product_id: int) -> CollectedProduct | None:
    """Load product from database."""
    conn = sqlite3.connect('data/ozon.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, name, category, keyword_ru, price_cny, sell_price_rub,
               weight_g, length_cm, width_cm, height_cm,
               main_image, images, description, sales_count,
               sku_options, sku_prices, sku_weights, sku_selected_index,
               title_ru_seo, topic_tags, rich_description,
               ozon_category_id, ozon_attributes,
               pipeline_result, verdict, url_1688, supplier,
               main_sku_name, pipeline_status
        FROM collected_products WHERE id = ?
    ''', (product_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    product = CollectedProduct(
        id=row[0],
        name=row[1],
        category=row[2],
        keyword_ru=row[3],
        price_cny=row[4],
        sell_price_rub=row[5],
        weight_g=row[6],
        length_cm=row[7],
        width_cm=row[8],
        height_cm=row[9],
        main_image=row[10],
        images=row[11],
        description=row[12],
        sales_count=row[13],
        sku_options=row[14],
        sku_prices=row[15],
        sku_weights=row[16],
        sku_selected_index=row[17],
        title_ru_seo=row[18],
        topic_tags=row[19],
        rich_description=row[20],
        ozon_category_id=row[21],
        ozon_attributes=row[22],
        pipeline_result=row[23],
        verdict=row[24],
        url_1688=row[25],
        supplier=row[26],
        main_sku_name=row[27] if len(row) > 27 else None,
        pipeline_status=row[28] if len(row) > 28 else None,
    )
    return product


async def test_enrichment(product_id: int = 5):
    """Test content enrichment for a product."""
    print(f"\n{'='*60}")
    print(f"Testing AI Content Enrichment for Product {product_id}")
    print(f"{'='*60}\n")

    # Load product
    product = get_product(product_id)
    if not product:
        print(f"Product {product_id} not found")
        return

    print(f"Original Product:")
    print(f"  Name: {product.name}")
    print(f"  Keyword RU: {product.keyword_ru}")
    print(f"  Title RU SEO: {product.title_ru_seo}")
    print(f"  Rich Description: {(product.rich_description or '')[:100]}...")
    print(f"  Category ID: {product.ozon_category_id}")

    # Get metadata
    from app.services.ozon_category_metadata import get_cached_metadata

    attrs_raw = json.loads(product.ozon_attributes or '{}')
    type_id = attrs_raw.get('_type_id')

    print(f"\nFetching metadata for category={product.ozon_category_id}, type_id={type_id}...")
    metadata = get_cached_metadata(product.ozon_category_id, type_id)

    if not metadata:
        print("ERROR: No metadata found. Run category metadata cache first.")
        return

    print(f"Metadata loaded:")
    print(f"  Required attributes: {len(metadata.get('required_attribute_ids', []))}")
    print(f"  Optional attributes: {len(metadata.get('optional_attribute_ids', []))}")
    print(f"  Total attributes: {len(metadata.get('attributes', []))}")

    # Test enrichment
    print(f"\n{'='*60}")
    print(f"Running Content Enrichment...")
    print(f"{'='*60}\n")

    from app.services.content_enrichment import enrich_product_content

    enriched_attrs, report = await enrich_product_content(
        product, metadata, use_ai=True
    )

    print(f"Enrichment Report:")
    print(f"  Title enriched: {report.title_enriched}")
    print(f"  Description enriched: {report.description_enriched}")
    print(f"  Selling points added: {report.selling_points_added}")
    print(f"  AI suggested attributes: {report.attributes_ai_suggested}")
    print(f"  Autofilled attributes: {report.attributes_autofilled}")
    print(f"  Total attributes filled: {report.total_attributes_filled}")
    print(f"  Required filled: {report.required_filled}")
    print(f"  Optional filled: {report.optional_filled}")

    if report.warnings:
        print(f"\nWarnings:")
        for w in report.warnings:
            print(f"  - {w}")

    if report.errors:
        print(f"\nErrors:")
        for e in report.errors:
            print(f"  - {e}")

    # Show enriched content
    print(f"\n{'='*60}")
    print(f"Enriched Content:")
    print(f"{'='*60}\n")

    print(f"Title RU SEO: {product.title_ru_seo}")
    print(f"\nRich Description (first 500 chars):")
    print(f"{(product.rich_description or '')[:500]}...")

    if hasattr(product, 'selling_points'):
        print(f"\nSelling Points:")
        points = json.loads(product.selling_points or '[]')
        for i, point in enumerate(points, 1):
            print(f"  {i}. {point}")

    # Show filled attributes
    print(f"\n{'='*60}")
    print(f"Filled Attributes:")
    print(f"{'='*60}\n")

    from app.services.content_enrichment import build_final_attributes
    final_attrs = build_final_attributes(enriched_attrs, metadata)

    print(f"Total attributes in payload: {len(final_attrs)}")

    # Group by required/optional
    required_ids = set(metadata.get('required_attribute_ids', []))
    required_attrs = []
    optional_attrs = []

    for attr in final_attrs:
        attr_id = attr['id']
        attr_name = ""
        for a in metadata.get('attributes', []):
            if a.get('id') == attr_id:
                attr_name = a.get('name', '')
                break

        value_str = ""
        for v in attr.get('values', []):
            if 'dictionary_value_id' in v:
                # Find dictionary value name
                for dv in metadata.get('dictionary_values', {}).get(str(attr_id), []):
                    if dv.get('id') == v['dictionary_value_id']:
                        value_str = dv.get('value', '')
                        break
            elif 'value' in v:
                value_str = v['value']

        if attr_id in required_ids:
            required_attrs.append((attr_id, attr_name, value_str))
        else:
            optional_attrs.append((attr_id, attr_name, value_str))

    print(f"\nRequired Attributes ({len(required_attrs)}):")
    for attr_id, name, value in required_attrs:
        print(f"  [{attr_id}] {name}: {value}")

    print(f"\nOptional Attributes ({len(optional_attrs)}):")
    for attr_id, name, value in optional_attrs[:20]:  # Show first 20
        print(f"  [{attr_id}] {name}: {value}")
    if len(optional_attrs) > 20:
        print(f"  ... and {len(optional_attrs) - 20} more")

    # Save result
    result = {
        'product_id': product_id,
        'enrichment_report': {
            'title_enriched': report.title_enriched,
            'description_enriched': report.description_enriched,
            'selling_points_added': report.selling_points_added,
            'attributes_ai_suggested': report.attributes_ai_suggested,
            'attributes_autofilled': report.attributes_autofilled,
            'total_attributes_filled': report.total_attributes_filled,
            'required_filled': report.required_filled,
            'optional_filled': report.optional_filled,
        },
        'title_ru_seo': product.title_ru_seo,
        'rich_description': product.rich_description,
        'selling_points': json.loads(getattr(product, 'selling_points', '[]') or '[]'),
        'attributes_count': len(final_attrs),
        'required_count': len(required_attrs),
        'optional_count': len(optional_attrs),
    }

    result_file = Path(f"data/enrichment_test_{product_id}.json")
    result_file.parent.mkdir(parents=True, exist_ok=True)
    result_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')

    print(f"\nResult saved to: {result_file}")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--product-id', type=int, default=5)
    args = parser.parse_args()

    asyncio.run(test_enrichment(args.product_id))
