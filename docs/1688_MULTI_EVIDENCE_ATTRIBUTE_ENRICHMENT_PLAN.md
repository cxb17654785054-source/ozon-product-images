# 1688 Multi-Evidence Attribute Enrichment Plan

Sprint: `1688 Multi-Evidence Attribute Enrichment Planning Sprint`

Status: docs-only / schema-only plan.

This plan defines how future 1688 collection can enrich Ozon attributes without
guessing product facts. It does not authorize 1688 access, Ozon/API calls, DB
writes, image processing, OCR, vision, AI/provider calls, or real adapter
execution.

## Current Product 38 Context

Product 38 currently has required attributes filled and the local final payload
preview remains high-quality:

- `payload_generated=True`
- `ready_for_high_quality_submit=True`
- `quality_level=HIGH`
- `score=100`
- `blockers=[]`
- optional warning count: `9 -> 0`

Some optional fields still require stronger facts before they can be written in
future products or future Product 38 enrichment passes:

- `color`
- `material`
- `quantity`
- `package`
- `video`
- warranty-style optional fields

Current Product 38 payload state is unchanged by this plan.

## Evidence Source Types

| Source type | Purpose | Can prove product fact by itself | Notes |
|---|---|---:|---|
| `1688_param_table` | Structured supplier parameter table | yes, when direct and specific | Preferred source for material, color, size, quantity, package facts. |
| `1688_sku_option` | SKU option labels and selected variants | yes, for variant-specific facts | Useful for color, size, style, and pack count when SKU options are explicit. |
| `1688_title` | Supplier product title | sometimes | Strong for broad product type, weak for precise material/color/quantity unless explicit. |
| `1688_detail_text` | Detail-page text blocks | sometimes | Useful when text explicitly states package contents, material, warranty, or usage. |
| `1688_package_info` | Package/shipping section | sometimes | Useful for package quantity and packaging form when the field is product-facing. |
| `1688_seller_statement` | Seller-provided claims outside structured params | low to medium | Needs corroboration for important claims. |
| `local_ozon_metadata_dictionary` | Ozon allowed values and dictionary ids | no | Validates allowed values only; it never proves the product fact. |
| `operator_confirmed` | Exception fallback / final boundary | yes, only when explicitly recorded | Not a routine main flow. Use only for exceptions or final authorization boundaries. |
| `image_vision_evidence_later` | Future image-based visual evidence | no in current scope | Requires separate future authorization before use. |
| `ocr_text_evidence_later` | Future OCR text from images | no in current scope | Requires separate future authorization before use. |

`local_ozon_metadata_dictionary` can map a normalized fact to an Ozon
dictionary value, but cannot be the only evidence that the fact is true for the
product.

`image_vision_evidence_later` and `ocr_text_evidence_later` are placeholders for
a separately authorized future sprint. They must not be used while image/OCR
execution is denied.

## Evidence Record Schema

```python
{
    "field": "...",
    "raw_value": "...",
    "normalized_value": "...",
    "source_type": "...",
    "source_ref": "...",
    "confidence": "high|medium|low",
    "collected_at": "...",
    "conflict_group": "...",
    "notes": "..."
}
```

Field notes:

- `field`: internal normalized field such as `color`, `material`, or `package`.
- `raw_value`: source text as collected.
- `normalized_value`: canonical value used for matching.
- `source_type`: one of the source types listed above.
- `source_ref`: stable reference to page section, SKU id, selector, local record,
  or operator record.
- `confidence`: evidence confidence before Ozon dictionary mapping.
- `collected_at`: timestamp for auditability.
- `conflict_group`: shared id for evidence records that answer the same fact.
- `notes`: short reason, limitation, or extraction detail.

## Ozon Attribute Mapping Schema

```python
{
    "ozon_attribute_id": 0,
    "ozon_attribute_name": "...",
    "candidate_value": "...",
    "dictionary_value_id": 0,
    "evidence_refs": [],
    "decision": "fill|defer|reject",
    "reason": "...",
    "confidence": "high|medium|low"
}
```

Decision meanings:

- `fill`: enough product evidence exists and the value is valid for the Ozon
  category/type dictionary.
- `defer`: potentially useful attribute, but evidence is missing, weak,
  unauthorized, or conflicting.
- `reject`: value is not supported by Ozon metadata, contradicts stronger
  evidence, or would create a misleading product claim.

## Confidence Rules

High confidence requires at least one direct structured source, or two mutually
consistent independent non-structured sources:

- direct `1688_param_table` entry
- explicit selected `1688_sku_option`
- direct package/quantity statement in `1688_package_info`
- `operator_confirmed` exception record

Medium confidence may come from one explicit non-structured source plus a
compatible dictionary match:

- explicit `1688_title`
- explicit `1688_detail_text`
- explicit `1688_seller_statement`

Low confidence includes vague, inferred, marketing, translated, or weakly
matched evidence. A single low-confidence record must not write optional
attributes.

## Conflict Handling

- If two high-confidence records disagree, `decision=defer`.
- If high confidence conflicts with medium or low confidence, keep the high
  confidence value only when the stronger source is direct and product-specific.
- If evidence is variant-specific, do not apply it to all product records unless
  the selected SKU is known.
- If evidence only exists in image/OCR sources while image/OCR is not
  authorized, `decision=defer`.
- If Ozon metadata has no matching allowed value, `decision=reject` or
  `decision=defer` depending on whether a manual mapping review is needed.

## Product 38 Deferred Optional Attribute Analysis

| Field | Evidence required | Why not filled now | Future 1688 source | Image/OCR authorization needed if only visual |
|---|---|---|---|---|
| `color` | Direct color from param table or selected SKU option | Current local facts do not prove color | `1688_param_table`, `1688_sku_option`, `1688_detail_text` | yes |
| `material` | Direct material value from structured params or detail text | No stable local material evidence; do not infer plastic/silicone/etc. | `1688_param_table`, `1688_detail_text`, `1688_seller_statement` with corroboration | yes |
| `quantity` | Explicit unit count, pieces per pack, or selected SKU pack count | No confirmed count; do not infer from listing title or default marketplace assumptions | `1688_sku_option`, `1688_package_info`, `1688_param_table` | yes |
| `package` | Explicit packaging contents or package type | No confirmed packaging facts | `1688_package_info`, `1688_detail_text`, `1688_param_table` | yes |
| `video` | Actual video asset reference and authorization to use it | No video evidence and no media execution authorization | Future media metadata collector only after authorization | yes |
| warranty-style optional fields | Explicit warranty/after-sales statement applicable to cross-border listing | No warranty statement and no platform promise should be invented | `1688_seller_statement`, `1688_detail_text`; needs policy review | yes if only shown in images |

## Write Rules

- No evidence means no write.
- Metadata only validates allowed values; metadata does not prove product facts.
- A single weak source must not write key optional attributes such as material,
  quantity, package, warranty, certification, or medical/functional claims.
- Conflicting evidence must not write; it enters `defer` with conflict details.
- Image/OCR evidence must not be used until a future sprint explicitly
  authorizes image/OCR/vision execution.
- `operator_confirmed` is only an exception fallback or final authorization
  boundary, not a routine main flow.
- DB write is only allowed after a separate explicit authorization sprint.
- Product-specific writes must be scoped to the target product id and must
  preserve existing required attributes unless an explicit correction is
  authorized.

## Future Implementation Plan

1. `1688 structured params collector`
   - Collect only structured supplier parameters.
   - Store evidence records with source refs and timestamps.

2. `SKU option evidence extractor`
   - Extract selected SKU option labels and variant-specific facts.
   - Keep SKU-scoped evidence separate from product-wide evidence.

3. `evidence normalizer`
   - Normalize raw Chinese/Russian/English values into internal canonical fields.
   - Preserve raw values and source refs for audit.

4. `Ozon attribute mapper`
   - Use `local_ozon_metadata_dictionary` to validate allowed dictionary values.
   - Produce mapping records with `fill|defer|reject`.

5. `conflict resolver`
   - Group records by `conflict_group`.
   - Apply confidence and conflict rules before any proposed write.

6. `DB write only after explicit authorization`
   - Default dry-run.
   - Product-scoped write only.
   - No real Ozon/API execution.
   - Output field-level diff before write and changed fields after write.

## Safety Boundary

This plan does not authorize:

- real 1688 access
- real Ozon/API access
- DB writes
- DB dump or full table scans
- image read/process/generation
- `data/collection_images` reads
- OCR, vision, AI/provider, or external API calls
- real adapter execution
- secrets, browser profile, cookies, `chrome_cdp_profile`, or `localStorage`
  reads
