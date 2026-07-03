# Task 8 UI Operator Acceptance Review Dry-Run

Task 8 adds a display-only `operator_acceptance_review` layer on top of the
Task 7 listing click automation chain dry-run output.

The review is for operator understanding only:

- `publish_candidate_panel` shows candidate previews, not publish permission.
- `exception_queue_panel` shows blocked items, blockers, diagnosis tags, and next queue action.
- `needs_more_evidence_panel` shows missing fields, required evidence, and next diagnosis action.
- `operator_attention_items` calls out rejected feeding amounts, including Product 54 / 7g / 7克 / 7 г.

Safety stays unchanged from Task 7:

- no DB connection
- no SQL execution
- no local DB write
- no exception queue write
- no Ozon write
- no publish
- `safe_to_publish=false`

Acceptance is satisfied when the operator can understand routing status, why
items cannot be published, and where diagnosis should continue. It does not ask
the operator to authorize each product for listing publish.

## UI Surface Dry-Run

`tools/build_operator_acceptance_review_ui_dry_run.py` converts the review
contract into a backend-embeddable display surface:

- Three operator panels: publish candidate preview, exception queue, and needs-more-evidence.
- Product 54 / 7g / 7克 / 7 г remains visible as rejected feeding amount.
- `publish_gate_ready` is shown as candidate preview only.
- The generated HTML uses `data-publish-allowed="false"` and `data-safe-to-publish="false"`.
- Forbidden UI actions include item publish authorization, Ozon publish, DB write, SQL execution, and exception queue write.

This surface is still dry-run only. It is a display contract, not a real DB
write path and not an Ozon publish path.

## Backend Page Wiring Dry-Run

`/operator/acceptance-review/dry-run` embeds the same dry-run UI surface in the
operator backend shell.

- The page uses deterministic local sample rows only.
- It shows one publish candidate preview, one Product 54 rejected feeding amount
  row, and one needs-more-evidence row.
- Product 54 remains blocked for rejected feeding amount variants: `7g`,
  `7克`, and `7 г`.
- `publish_gate_ready` remains a preview state: `publish_allowed=false`,
  `safe_to_publish=false`, and `ozon_write_performed=false`.
- The route does not import database sessions, Ozon clients, OCR, vision, or AI
  providers.
- The page exposes safety flags for operator review and does not expose publish,
  SQL, local DB write, exception queue write, or per-item publish authorization
  actions.

## Chinese Operator Readability Update

The backend page is localized for operator review:

- The first screen explains in Chinese that the page is for understanding
  routing, blockers, and next diagnosis direction.
- The three panels are labeled as `发布候选预览`, `异常队列`, and
  `需要更多证据`.
- Product 54 is explained in Chinese: `7g / 7克 / 7 г` is rejected because it
  looks like a feeding amount rather than trusted product weight.
- The safety area shows human-readable Chinese labels while preserving the raw
  dry-run flags for test and engineering traceability.
- Operator review is optional for the owner unless they want to personally
  confirm readability. It is not an approval step for DB writes or Ozon publish.
