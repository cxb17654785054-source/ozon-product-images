#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Test brand attribute handling.
"""
import json

# Load metadata
with open('data/ozon_metadata/category_17028968_type_95238.json', 'r', encoding='utf-8') as f:
    metadata = json.load(f)

brand_values = metadata.get('dictionary_values', {}).get('85', [])
print(f"Total brand values: {len(brand_values)}")

# Check what dictionary_value_id was used
used_id = 33228
print(f"\nChecking dictionary_value_id {used_id}:")
for v in brand_values:
    if v.get('id') == used_id:
        print(f"  Found: {v}")
        break
else:
    print(f"  ID {used_id} not found in dictionary")

# Look for common no-brand patterns
print("\nSearching for no-brand options...")
no_brand_keywords = [
    'нет бренда', 'no brand', 'без бренда', 'unbranded',
    'неизвестный', 'unknown', 'generic', 'other', 'none', 'n/a'
]

found = []
for v in brand_values:
    val = str(v.get('value', '')).lower()
    for kw in no_brand_keywords:
        if kw in val:
            found.append(v)
            break

if found:
    print(f"Found {len(found)} no-brand options:")
    for v in found[:10]:
        print(f"  ID {v['id']}: {v['value']}")
else:
    print("No no-brand options found!")

# Check if "E" (ID 5580027) is valid
print("\nChecking ID 5580027 (E):")
for v in brand_values:
    if v.get('id') == 5580027:
        print(f"  Found: {v}")
        break

# Print all single-letter or very short brands
print("\nShort brand names (<=3 chars):")
short_brands = [(v['id'], v['value']) for v in brand_values if len(str(v.get('value', '')).strip()) <= 3]
for id, val in short_brands[:20]:
    print(f"  ID {id}: '{val}'")
