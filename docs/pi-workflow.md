# Use Spec Slices 0.9.1 in Pi

Spec Slices checks how much of a software specification fits in the current
model session. On machines with limited memory or processing capacity,
a local model server may use a smaller context window. Pi supplies the
window and current usage, and Spec Slices accounts for the response reserve.
If the text fits, use it directly. Otherwise, the model can read linked
passages as needed. The same assessment applies to hosted models.

Start Pi at the project root with Python 3.10+ available as `python3`.
Install the Pi package with `pi install npm:@claytonfraga/spec-slices@0.9.1`
and restart Pi. Keep one copy of the adapter active. Select your model
and use these commands in a trusted project.

| Command | What it does |
| --- | --- |
| `/slice-assess` | Checks whether the active specification fits the available context. Leaves documents unchanged. |
| `/slice-budget` | Shows the context window, usage, reserve and page size. Add `explain` for details. |
| `/slice-verify T003.1` | Runs locally approved checks for the specified unit while Pi is idle. |

## Portuguese prompt for Pi

> Use Spec Slices para avaliar se a especificação ativa cabe no contexto
> atual. Se couber, diga que posso desenvolver sem fatiar. Explique
> qualquer incerteza na medição. Preserve os documentos e avalie apenas
> o espaço necessário, sem certificar os requisitos.

Pi can call `spec_slices_assess` for this request. The result concerns the
selected documents and current session. A later turn may have less space.
The adapter refreshes model and usage data for Pi shell commands. If no
matching tokenizer is available, the CLI labels its UTF-8 byte estimate.

- **fits** means you can read the originals and develop without slicing.
  Check requirements and acceptance evidence separately.
- **slice** means the documents exceed the available space. If even a
  minimum page will not fit, free context before reviewing.
- **unknown** means the current measurements are insufficient. Check
  `/slice-budget explain` and reassess when usage is available.
- **empty** means the selected specification has no Markdown content.
  Confirm the feature and its files.

## Review sources manually

Use Pi's shell for commands that need the active model measurements.
With a default user-level npm installation, the script path is

```sh
SLICES="$HOME/.pi/agent/npm/node_modules/@claytonfraga/spec-slices/extension/scripts/slices.py"
python3 -B "$SLICES" --assess --feature specs/001-library
python3 -B "$SLICES" --review --keep-originals --feature specs/001-library
```

Replace the example feature with your directory under `specs/` or
`.specs/features/`. Specify the path when several features exist.
`--review` assesses the documents before building pages. To explicitly
request pages for a short specification, add `--force-slices` with a known
context window. Keep `--keep-originals` to prevent conversion of source
documents. If the result contains a `review_id`, use it for navigation.

```sh
python3 -B "$SLICES" --map T003 --review-id "$ID"
python3 -B "$SLICES" --page 1 --review-id "$ID"
python3 -B "$SLICES" --status --review-id "$ID"
```

Set `ID` to the returned identifier. Follow `prev:N` and `next:N` using
the same review ID. Read the complete relevant passage in source order,
including exceptions. Delivery of a page alone cannot establish acceptance.

## Inspect a specific task and its checks

Use exact identifiers from the project. `--facts` reports literal declarations
and their sources. Missing declarations leave dependencies undetermined.
The project and its maintainers decide execution order.

```sh
python3 -B "$SLICES" --task T003
python3 -B "$SLICES" --facts T003
python3 -B "$SLICES" --check-plan
```

Inspect the plan before authorizing any local command. If you approve it,
pass its SHA-256 digest to `--approve-checks`. For example, to run the
approved checks for unit `T003.1`, use `/slice-verify T003.1` or
`python3 -B "$SLICES" --verify-unit T003.1`. Projects with a configured
typed gate can run `python3 -B "$SLICES" --gate-unit T003.1`.
Review evidence against the source requirements and the project's
acceptance policy.
