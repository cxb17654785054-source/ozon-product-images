# FM-004 Dog Toy Category Mapping Alternatives

Updated: 2026-06-09

## Current Blocker

`FM-004` / `игрушка_собак` still has no import-safe Ozon `description_category_id/type_id` pair.

Rejected pair remains forbidden:

- `description_category_id=17028968`
- `type_id=95238`
- Ozon error: `description_category_has_no_description_type`

Seller UI path evidence is useful for orientation only. It is not import-safe positive evidence until a real pair or an official template proves it.

## Expanded Routes

### Route A: Official Dog-Toy XLS Template

Goal: download the exact official template for the visible path `宠物用品 > 宠物护理用品 > 宠物玩具`.

Evidence required:

- template file path
- decoded `DESCRIPTION_CATEGORY_ID`
- decoded type metadata or field config proving the product type
- no match to rejected pair `17028968/95238`

Status: highest signal, currently blocked by unstable Chrome/template selector.

### Route B: Online Table Dynamic Validation

Goal: use Online Table only as a validation surface, not as final upload.

Evidence required:

- visible category/type path
- required fields
- dynamic validation text
- candidate `description_category_id/type_id`
- final upload not performed

Status: safe if operated read-only, but current UI automation is unreliable.

### Route C: Ozon Official Category API Metadata Re-scan

Goal: re-scan official description-category tree and attribute metadata for pet toy adjacent nodes instead of only re-checking old candidates.

Candidate families:

- `Игрушка для животных`
- `Аксессуары для дрессировки`
- dog training/accessory toy-like branches
- pet care/play branches with direct dog-toy required attributes

Evidence required:

- pair exists in official tree
- required attributes are retrievable
- pair is not inherited from a parent node
- pair is not in rejected evidence

Status: can produce candidates, but not enough alone unless paired with import-safe or template evidence.

### Route D: Minimal Sandbox Import Validation

Goal: validate 2-3 candidate pairs with a deliberately isolated dummy offer in the same guarded framework, then read import status.

Evidence required:

- explicit human confirmation token
- one dummy offer only
- no price write
- no stock write
- no warehouse write
- read import status result

Status: strongest practical proof, but it is a real Ozon write path and requires new explicit authorization.

### Route E: Product-Family Remap Instead of Type Fight

Goal: stop treating exact dog-toy type as the only answer. If Ozon keeps refusing pet-toy import pairs, classify the family into a broader but defensible pet-supplies / pet accessory / dog accessory / training-interaction product family only when product facts support it.

Evidence required:

- source product facts support the target family
- official category/type pair is safe
- no misleading listing title or attributes
- both product `7` and `8` are covered or product `8` remains separately blocked

Status: now the preferred next line of investigation after the exact pair failed. It must not misclassify dog toys just to pass a gate.

## Reflection: What Was Wrong With The Old Thinking

The previous route was too narrow. It treated `FM-004` / `игрушка_собак` as if Ozon must accept an exact dog-toy type. That is not true. `FM-004` is our internal family label; Ozon only needs a category/type path that is truthful, importable, and supported by attributes.

The real invariant is not "must be exact dog-toy". The real invariant is:

```text
truthful product facts
-> non-misleading category
-> Ozon validation/import safety
-> reusable family mapping
-> semantic precision where available
```

So `17028968/95238` failing means exactly one thing: that pair is bad. It does not prove all pet-supplies paths are bad.

## Broad Pet-Supplies Remap Rules

Allowed candidate directions:

- pet supplies
- pet accessories
- pet training or walking accessories
- interaction/play accessories
- generic animal accessories
- dog accessory paths where the actual product facts support dog use

Reject candidate directions:

- pet bed, unless the product is actually a bed
- pet food or treat
- clothing or shoes
- medicine, veterinary, hygiene, or cleaning item
- child toy or human toy
- any path that forces the title, image, attributes, or use case to lie

Every candidate must record:

- candidate `description_category_id/type_id`
- source path or evidence source
- product fact fit for products `7` and `8`
- required attribute fillability
- inherited-parent risk
- rejected-pair risk
- misleading-risk explanation
- whether it needs official XLS / Online Table / dynamic validation

## Execution Order

1. Build `tools/build_fm004_pet_supplies_broad_remap_report.py`.
2. Read existing local candidates and alternative reports.
3. Produce `data/research/fm004_pet_supplies_broad_remap_report_read_only.json`.
4. Separate candidates into `safe_remap_candidate`, `needs_template_validation`, and `reject_remap_candidate`.
5. Try Route A or B only for the top broad candidates.
6. If Route A/B still cannot expose IDs, ask for explicit Route D authorization with a tiny dummy-offer validation plan.
7. Only after positive evidence exists, write family mapping for `FM-004` and re-run local preflight for products `7` and `8`.

## Non-Negotiable Rules

- Do not reuse `17028968/95238`.
- Do not treat UI path text as import-safe evidence.
- Do not solve product `7` alone; the family mapping must cover product `7` and product `8`.
- Keep product `8` facts gap separate: `price_fact`, `weight_fact`, and `dimension_facts`.
- Do not perform real publish, final upload, price, stock, warehouse, account mutation, or secret/session reads without explicit authorization.
