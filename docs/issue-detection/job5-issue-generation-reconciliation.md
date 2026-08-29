# Job 5 Issue Generation Reconciliation

## Why This Changed

Job 5 previously allowed a generated cluster to reuse an active issue before the cluster became its own issue. Because active issues were reloaded for each cluster, an issue created by Cluster A could become visible to Cluster B in the same Job 5 cycle. That made different newly generated clusters eligible to absorb each other immediately.

The same path also let embedding/location similarity act too strongly before issue-level event identity checks ran. A concrete failure was a `Demonstrasi DPR` cluster dated `2026-08-27` reusing a `Sidang Tahunan MPR` issue dated `2026-08-14`.

## Previous Flow

```text
cluster
  -> build proposed issue metadata
  -> compare proposed issue to active issues
  -> reuse existing issue or create new issue
  -> later run global existing issue reconciliation
```

## New Flow

```text
capture PREEXISTING issue IDs
  -> create a real issue for each valid cluster
  -> assign members and refresh metadata/centroid
  -> collect created IDs as NEW_THIS_CYCLE
  -> reconcile PREEXISTING <-> PREEXISTING only
  -> reload surviving PREEXISTING issues
  -> reconcile NEW_THIS_CYCLE -> PREEXISTING only
```

## Definitions

`PREEXISTING` means an issue ID captured before the current normal Job 5 generation cycle creates new issues. The snapshot does not expand during the run.

`NEW_THIS_CYCLE` means an issue created from a valid cluster in the current normal Job 5 generation cycle.

## Snapshot Semantics

The preexisting snapshot uses the same active/cooling-down, merge-window, centroid-present eligibility used by normal issue reconciliation. It is kept in service-layer memory for the current run; no schema change is required.

## Same-Cycle Separation

`NEW_THIS_CYCLE <-> NEW_THIS_CYCLE` reconciliation is forbidden during the first reconciliation pass. This is intentional even when embedding similarity is high. If two new issues are truly duplicates, they can be considered as ordinary preexisting issues in a later cycle or explicit backfill.

## NEW To PREEXISTING Reconciliation

Each new issue is ranked against surviving preexisting issues using embedding similarity. Similarity only retrieves plausible candidates. Merge decisions use issue-to-issue event/case identity logic, including shared anchors, conflict reasons, specific-event safeguards, and LLM validation for ambiguous merge candidates.

## Survivor Policy

For the dedicated `NEW_THIS_CYCLE -> PREEXISTING` stage, the preexisting issue is the preferred survivor. The new issue is the merge source. This preserves stable issue IDs, portal URLs, lifecycle continuity, and historical context. The global `_choose_merge_survivor()` policy is unchanged.

## Candidate Retrieval Vs Event Identity

Embedding similarity is not proof of same event. It means the candidate is worth evaluating. Final merge requires event/case identity compatibility.

## SPECIFIC_EVENT Temporal Rules

The broad `delta_days <= 14` date compatibility remains useful for ongoing cases and event series, but it is too permissive as strong same-event evidence for explicitly dated `SPECIFIC_EVENT` pairs.

For `SPECIFIC_EVENT`, temporal evidence is strong only when dates match, explicit ranges overlap, or one event date falls inside the other's explicit range.

Near dates, such as a one-day offset, are weak/neutral evidence and require stronger event identity from context, identifying details, event name, or compatible event type.

Clearly separated dated `SPECIFIC_EVENT` pairs produce temporal conflict and must not merge merely because they share location, institution, broad context, or high embedding similarity.

## Soft Signals

`event_tokens_mismatch` and `main_entity_mismatch` are not global hard rejects. A single real event can have multiple news angles and different actors, such as a Sidang Tahunan speech, attendee reaction, vice-presidential attendance, and beneficiaries introduced during the speech.

## Merge History

`social_issue_merge_history` records issue-to-issue reconciliation outcomes according to current persistence semantics. It is not an exhaustive all-pairs table. Logs distinguish evaluated, rejected, skipped, guarded, and merged pairs.

## Observability

The `NEW_THIS_CYCLE -> PREEXISTING` stage logs:

- `job_id`
- `new_issue_id`
- `preexisting_issue_id`
- issue scopes
- candidate similarity
- merge score
- decision and reason
- event dates and ranges
- temporal relation
- shared case anchors
- conflict reasons
- survivor/source IDs on merge

Raw embedding vectors are not logged.

Summary logs include snapshot size, surviving preexisting count, new issue count, candidate pairs, evaluated pairs, merge candidates, do-not-merge count, merged count, and skipped count.

## Performance

The new flow avoids uncontrolled full Cartesian comparison. New issues are ranked against preexisting candidates and limited to top-K before issue-level identity decisions and LLM validation.

## Portal Visibility

Repository writes commit independently, so a new issue can be briefly visible before reconciliation merges it into a preexisting issue. This is a known trade-off. Job 5 does not use a giant transaction or add staging status in this change.

## Regression Examples

Must remain same issue:

- Prabowo pidato Sidang Tahunan MPR, `2026-08-14`
- Jokowi memberi jempol setelah pidato, `2026-08-14`
- Gibran hadir Sidang Tahunan, `2026-08-14`
- penerima manfaat diperkenalkan saat pidato, `2026-08-14`

Must remain same issue:

- Muktamar range `2026-08-27` to `2026-08-28`
- Muktamar update on `2026-08-28`

Must stay separate:

- Sidang Tahunan MPR, `2026-08-14`
- Demonstrasi DPR, `2026-08-27`

Must stay separate during the creation cycle:

- Cluster A creates `NEW_210`
- Cluster B creates `NEW_211`
- `NEW_210` and `NEW_211` are not compared or merged in that cycle

## Do Not

- Do not make `event_tokens_mismatch` a global hard reject.
- Do not make `main_entity_mismatch` a global hard reject.
- Do not loosen primary-topic merge semantics in this change.
- Do not compare `NEW_THIS_CYCLE` issues with each other during first reconciliation.
- Do not run normal global reconciliation unfiltered after generation.
- Do not duplicate merge lifecycle logic.
- Do not introduce a giant DB transaction for portal visibility.

## Future Changes

Keep these as separate proposals:

- cross-topic merge
- centroid drift hardening
- automatic same-cycle deduplication
- portal staging/publish status
- threshold tuning
