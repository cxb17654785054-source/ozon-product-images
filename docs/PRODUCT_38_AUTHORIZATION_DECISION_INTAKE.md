# Product 38 Authorization Decision Intake

This document is a record-only authorization decision template for Product 38. It is not an execution entrypoint, publish command, DB migration, image workflow, adapter implementation, or API call.

## Source authorization request

- Source document: `docs/PRODUCT_38_FINAL_AUTHORIZATION_REQUEST.md`
- Current status: waiting for explicit user decision
- Default rule: all `DENY` unless explicitly approved

## Decision checklist

Product ID: 38

```text
[ ] DB listing field write
Decision: APPROVE / DENY / DEFER
Scope: product_id=38 only
Notes:

[ ] Ozon publish API write
Decision: APPROVE / DENY / DEFER
Scope: product_id=38 only
Depends on: DB listing field write approval
Notes:

[ ] real image execution
Decision: APPROVE / DENY / DEFER
Scope: product_id=38 only
Notes:

[ ] real adapter execution
Decision: APPROVE / DENY / DEFER
Scope: product_id=38 only
Notes:
```

## Machine-readable decision schema

This schema is a record-only example. It does not grant authorization by being present in the repository.

```json
{
  "version": "product_38_authorization_decision_intake_v1",
  "product_id": 38,
  "record_only": true,
  "execution_allowed": false,
  "actual_publish_allowed": false,
  "decisions": {
    "db_listing_field_write": "DENY",
    "ozon_publish_api_write": "DENY",
    "real_image_execution": "DENY",
    "real_adapter_execution": "DENY"
  },
  "default_rule": "DENY_UNLESS_EXPLICITLY_APPROVED",
  "notes": []
}
```

## Important safety rule

This document does not grant authorization by itself.

Only a direct user message with explicit `APPROVE` decisions can authorize the next bounded implementation sprint.

Ambiguous messages such as "继续", "可以", "推进", or "下一步" do not authorize DB write, Ozon publish, image execution, or adapter execution.

## Safety boundary

- This document is record-only.
- It does not execute DB write.
- It does not execute Ozon publish.
- It does not read, process, or generate images.
- It does not call OCR, vision, AI/provider, or external API.
- It does not create a real adapter.
- It does not add a provider SDK.
- It does not add proposal fields.
- It does not add daily workflow fields.
