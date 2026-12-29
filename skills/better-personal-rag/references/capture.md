# Save a reusable finding

Automatic capture creates only `Agent归纳` (agent synthesis). The agent may summarize a method or a reproduced failure and attach minimal evidence. Use the [manual workflow](provenance.md) for explicitly authorized quotations or other record types.

## Decide whether to retain anything

1. Check that both lookup and retention are permitted. Require a new, transferable finding supported by the current work and permission to reuse every excerpt. Skip routine questions, maintenance, unverified claims, and the act of archiving itself.
2. Exclude conversations, personal or restricted information, accounts, credentials, access details, absolute paths, and unrelated code. Check titles, aliases, examples, paths, and output as well as prose. Automated detection can miss sensitive material. Never bypass a restriction by renaming or copying a file.
3. Search with alternate wording before writing. If the same finding already has equivalent evidence, stop. Check related history before revising an existing topic.
4. For a revision, inspect full `show ID` and `chain ID`. Require the latest record to have `type=Agent归纳`, `speaker=Agent`, `recorder=Agent`, a `series` starting with `reuse-`, and the same `project` and `topic`. Preserve their exact spelling. If ownership or version is unclear, skip the revision.

## Prepare a draft

Write a UTF-8 JSON file in a private, unsynced temporary location outside the library and source repository. Never commit drafts, real records, or preview output to version control. The following invented example illustrates the format. Never submit it to a real library. Replace the values with independently verified evidence from the current work.

```json
{
  "project": "SampleBins",
  "topic": "half-open intervals",
  "title": "边界值只入一个区间",
  "title_en": "Assign a boundary value to one bin",
  "summary_en": "Adjacent closed intervals counted a shared endpoint twice. Half-open intervals assigned each tested integer to one bin. Floating-point inputs remain untested.",
  "revision": "integer fixture r3",
  "aliases": ["区间边界", "shared endpoint"],
  "applies": "Adjacent integer bins with an exclusive final upper bound.",
  "steps": [
    "Include each lower bound and exclude its upper bound.",
    "Test the values immediately below, at and above the shared endpoint."
  ],
  "level": "软件测试",
  "observed": "The counts for inputs 4, 5 and 6 were 1, 1 and 1.",
  "limits": "Two adjacent bins only. No floating-point inputs were tested.",
  "event_at": null,
  "time_basis": "The test output has no timestamp.",
  "proof": [{"file": "checks/counts.txt", "first": 1, "last": 3}],
  "example": {
    "file": "checks/bins.py",
    "first": 1,
    "last": 4,
    "usage": "Run with Python 3 on inputs 4, 5 and 6. Expect one match per input."
  },
  "expected_version": 0
}
```

- Use `title` in the project's language and an English `title_en`. Write `summary_en` yourself in one to three English sentences covering conditions, observation, method, validation, and limits. Use one or two distinctive aliases where helpful. Keep evidence in its original language and preserve exact errors, code, values, and units. Never attribute an agent inference to the user.
- Give 1–6 concrete `steps`. Choose one exact `level` value from the table. Describe what you actually observed and what remains untested.
- Set `event_at` to a supported date or an ISO timestamp with a time zone. If unknown, use `null` and explain why in `time_basis`. Do not assign the capture date to an undated event.
- Start with `expected_version` set to `0` and omit `supersedes`. To revise, use the current integer version and set `supersedes` to the direct predecessor's ID. Update evidence and revision details, then preview again. The tool generates the ID and series.

| `level` | Evidence |
| --- | --- |
| `软件测试` | Software test |
| `实物实测` | Physical measurement |
| `文档核对` | Document check |
| `计算复核` | Calculation check |
| `失败复现` | Reproduced failure |
| `演示验证` | Demonstration |

## Select excerpts

Use ordinary UTF-8 files no larger than 2 MiB each, under the approved `--root` and outside the library. Give relative paths with forward slashes. Avoid hidden files and directories, links, credentials, and conversation files. Use a supported extension such as `.txt`, `.log`, `.md`, `.csv`, or `.py`. The allowed set is `FORMATS` in [intake.py](../scripts/intake.py).

Use one-based inclusive `first` and `last` line numbers. The tool normalizes line endings to LF. Each excerpt needs at least four characters after trimming. Supply 1–3 distinct `proof` excerpts of up to 60 lines and 6 KiB each. An optional `example` may contain up to 160 lines and 16 KiB. Include prerequisites and expected behavior in `usage`. Keep the example distinct from proof. A minimal, permitted excerpt of actual output can serve as proof. Never write an expected result and present it as observed output.

## Preview, save, and verify

Replace `<BPR_KB_PATH>` with the absolute path to `scripts/kb.py` from this installed [skill](../SKILL.md). Replace the example paths with the draft and evidence root. Preview works without an embedding model.

```sh
python -I -B -X utf8 "<BPR_KB_PATH>" preview "draft.json" --root "project"
```

If `state` is `unchanged`, stop. For `preview`, verify `library_id`, `id`, `version`, and every entry in `files`. These contain the proposed note, excerpts, and any example. Review both factual accuracy and permission to retain them. Treat the output as private. The fingerprint binds the preview to the library, draft, and inputs. It grants no permission.

Only after a successful review, use the same paths and the exact returned `token`. Local saves work without the optional engine.

```sh
python -I -B -X utf8 "<BPR_KB_PATH>" save "draft.json" --root "project" --token "PREVIEW_TOKEN"
```

- `saved` means the Markdown was committed and Basic Memory retrieved the permalink. Search again with a differently worded English question and a distinctive original term.
- `saved_local` means the record was saved and read back locally. Expect `index_pending=true`. Verify with a distinctive literal term present in the record. Vector retrieval needs a later, separately authorized `prepare` from the trusted repository.
- `committed_index_pending` (exit 3) means the record is already on disk. **Do not save it again.** Run `check`. If the library is intact and the engine is prepared, run `index --full` when authorized. Verify with `show ID --evidence` and a fresh `recall`, using literal search if the engine is unavailable. Report any pending recovery.
- On a conflict, reread the record, chain, and inputs. Preview again only if still justified. Never increment a version blindly, delete a lock, or edit the manifest.

For either successful save, compare `readback` and the fresh recall result with the expected ID. Inspect `show ID --evidence` for the expected `source`, `examples`, and attachment contents. If recall misses the record, report that separately and avoid a duplicate write. Remove your temporary drafts when finished. Report the actual record ID, evidence level, verification outcome, and relevant limitations without reproducing sensitive material.
