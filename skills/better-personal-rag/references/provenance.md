# Evidence, attribution, and revision history

Each record covers one statement or finding from one source context. Verify `speaker`, `speaker_name`, `source`, `origin`, `locator`, and any `source_id` before citing it. The `recorder` entered the record. The title and `agent_summary` are retrieval aids. The summary is always attributed to `Agent`. Quote only a verified verbatim body under `原文与依据` (original text and evidence) and check its registered original.

## Speakers and record types

English aliases are for query filters. In a draft, use the exact stored `speaker` and `type` values. Keep the original language for quotations and evidence.

| `--speaker` | Stored `speaker` | `--kind` | Stored `type` |
| --- | --- | --- | --- |
| `user` | `用户` | `question` | `用户提问` |
| `user` | `用户` | `request` | `用户要求` |
| `user` | `用户` | `decision` | `用户决定` |
| `user` | `用户` | `correction` | `用户更正` |
| `user` | `用户` | `statement` | `用户陈述` |
| `agent` | `Agent` | `suggestion` | `Agent建议` |
| `agent` | `Agent` | `summary` | `Agent归纳` |
| `agent` | `Agent` | `explanation` | `Agent说明` |
| `other` | `第三方` | `third-party` | `他人发言` |
| `source` | `资料` | `source` | `资料摘记` |
| `unknown` | `未知` | `unknown` | `来源待核` |

A user question does not establish a decision. A passing test cannot establish user acceptance. An adopted proposal keeps its agent attribution. When identity is uncertain, preserve that uncertainty and avoid inferring a name from the account or device.

## Times and revisions

- `event_at` records when the event occurred. Use a date or an ISO instant with its time zone. If unknown, use `null` and explain the gap in `time_basis`. The tool assigns `recorded_at` when the record enters the library.
- `valid_from` includes the start. `valid_until` excludes the end. Without an explicit start, event time normally determines effectiveness. An undated record can appear in the current view but is excluded from a historical event view if its start is unknown. Never invent clock precision for a date-only record.
- `series` identifies a linear history. A manual first version has a unique `id`, `expected_version` of `0`, and no predecessor. `series` defaults to the initial ID. To revise it, read `chain ID`, give the new record a fresh ID, retain the series, set `expected_version` to the latest recorded version, and set `supersedes` to that version's ID. Preserve project, type, speaker, and speaker name. Expiration of a successor never revives an older version.
- Use `recall --as-of` for effective versions at a given time. Add `--time recorded` to restrict the view to records already entered by then. `chain ID` gives the full revision sequence. Its activity flags refer to the present.

## Manual entry with explicit permission

Use this route only for a deliberate, authorized entry. Obtain explicit permission covering the exact excerpt before retaining anyone's words. Never import a whole conversation, private identifiers, credentials, or restricted material. Keep drafts and preview output private, outside the library, source repository, and synced directories. Do not publish real records, even as test data.

This invented question shows the shape of a UTF-8 JSON draft. Never write it to a real library.

```json
{
  "id": "sample-label-question-1",
  "project": "SampleLabels",
  "revision": "mockup 2",
  "title": "询问是否保留空标签",
  "title_en": "Question about empty labels",
  "summary_en": "The speaker asked whether empty labels would be preserved in the preview.",
  "type": "用户提问",
  "recorder": "Sample editor",
  "expected_version": 0,
  "message": {
    "speaker": "用户",
    "speaker_name": "用户",
    "source_id": "sample-mockup-2-question-1",
    "origin": "Synthetic review",
    "locator": "Question 1",
    "event_at": null,
    "time_basis": "No date appears on the example.",
    "quote": "Will the preview keep empty labels?"
  }
}
```

Use a unique `source_id` for each continuous original passage. `message.quote` holds the exact excerpt, at most 6,000 characters, with LF line endings and no surrounding whitespace. Preserve qualifications and context. Do not add `body`, `proof`, `example`, or duplicate speaker and time fields at the top level of a message draft. For `用户要求`, `用户决定`, and `用户更正`, include a top-level `intent_quote` copied directly and continuously from the utterance. Omit it for other types.

For a document note, omit `message`. Use top-level `speaker` (`资料`), `speaker_name`, `type` (`资料摘记`), `status`, `event_at`, `time_basis`, `body`, and 1–3 `proof` entries alongside the common record fields. Use the [excerpt rules](capture.md) for sources and an optional example. The tool creates the relative links. For unknown attribution, use `来源待核` with speaker `未知` and status `待核实` (unverified).

Replace `<BPR_KB_PATH>` with the absolute path to `scripts/kb.py` from this installed [skill](../SKILL.md). Use the authorized evidence directory even for a message draft. First, inspect the proposed files, attribution, library identity, and scope.

```sh
python -I -B -X utf8 "<BPR_KB_PATH>" manual-preview "draft.json" --root "evidence"
```

Only after a valid preview and within the permission already granted, substitute the returned fingerprint and save.

```sh
python -I -B -X utf8 "<BPR_KB_PATH>" manual-save "draft.json" --root "evidence" --token "PREVIEW_TOKEN"
```

Follow the [save and recovery checks](capture.md). Use the correct speaker and type in the follow-up query because the default view omits conversations. Check the saved body against the authorized excerpt and remove your temporary draft.

## Verify an adoption or withdrawal

Only a user request, decision, or correction can assert adoption. Inspect both verbatim originals and their chains. Require one explicit affirmative statement and a single, fully matching action in the same project. The action must match after recognized introductory phrases are removed. Preserve case, units, and identifiers. Never omit a qualification to make a match.

For example, an agent might say “I suggest we keep empty labels.” and a user might later say “I agree to keep empty labels.” For this invented pair, the top-level user fields would be as follows if the original proposal had the indicated ID.

```json
{
  "adopts": ["sample-label-proposal-1"],
  "intent_quote": "I agree to keep empty labels.",
  "acceptance": "keep empty labels"
}
```

- Each new link names exactly one `Agent建议` record. `acceptance` must be a specific continuous phrase in both the user's `intent_quote` and the proposal. A bare “yes”, a paraphrase, refusal, trial, conditional offer, or ambiguous reply is insufficient. Preserve only the authorized words in such cases.
- Verify the time of both statements and the proposal version in effect. The adoption cannot take effect before the user's statement or the proposal. If two date-only records on the same day leave the order unclear, omit the link. Validation cannot independently establish identity, tone, or intent.
- To retract a previous adoption, revise the **user's** record in its original series and type. Supply a new ID, the new quotation, its actual time basis, and a fresh `intent_quote`. Omit `adopts` and `acceptance`. A separate correction in a different series leaves the original decision intact.
- Check `--unconfirmed` and historical views before and after a change. A later undated revision can make a previous adoption uncertain. On `timeline_warning` read the entire chain and compare the recorded-time view. Never infer continuing consent from an earlier version. Historical consent does not authorize a new operation.

## Protect the library

`notes/` holds Markdown records. `资料/<project>/原件/` holds original excerpts and `资料/<project>/示例/` holds examples. Keep the manifest `vault.json` and registered files under one controlled writer. Avoid direct edits, other Basic Memory writers, or concurrent sync writes. The CLI rechecks inputs under a lock and replaces the manifest atomically. A multi-file commit can still be interrupted. Use `check` to identify discrepancies and preserve recoverable backups under the owner's control. Never delete a lock or alter history to force a save.
