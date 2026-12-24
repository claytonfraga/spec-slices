# Spec Slices

## Why divide a specification?

An implementation task may refer to a rule in the specification, a field in a
contract and an exception in the plan. Reading every document leaves less
room for the conversation, the code and the next test result. Reading only
the task risks losing the exception.

Spec Slices 0.4.0 is an experimental extension for GitHub Spec Kit. It gives
the model a way to follow evidence across documents while keeping each
request small enough to inspect. The goal is to preserve correct decisions
as the available context shrinks. Lower token use alone cannot establish
that the result is correct.

### Context windows in specification-driven development with LLMs

A software specification gives an agent criteria for deciding whether a
change meets a requirement. A test can pass while the change still violates
a constraint recorded elsewhere. ArchCode uses functional and non-functional
requirements to generate code and tests (Han et al., 2024). ChatDev studies
how agents exchange information across design, coding and testing
(Qian et al., 2024). In a Spec Kit workflow, each of those steps can call for
a different passage from the same specification.

A large language model (LLM) has a context window measured in tokens. The
input, conversation history and generated response share that capacity.
Even when the input fits, the position of a fact can affect whether the
model uses it. Liu et al. (2024) observed lower accuracy when relevant
evidence appeared in the middle of the input in their retrieval tasks.
Hsieh et al. (2024) linked this pattern to an attention bias toward the
beginning and end of the sequence in the models they studied.

LLMLingua reduces prompt length by selecting tokens to retain
(Jiang et al., 2023). Spec Slices changes how the agent accesses the
document. A page preserves the original wording, and the agent can request
another page when a decision depends on an exception. The hypothesis is
that this access pattern can preserve correct findings when the client
would otherwise compact its history. A missed exception is evidence
against preservation even when the resulting prompt uses fewer tokens.

### Local LLMs, open-weight models and digital sovereignty

Running an open-weight model on hardware under your control lets you choose
where inference takes place, subject to the model license. Memory limits
still constrain deployment. FlexGen distributes model data and computation
across GPU, CPU and disk (Sheng et al., 2023). The memory occupied by cached
attention keys and values also varies with sequence length
(Kwon et al., 2023). Spec Slices uses the window reported by the local server and any
lower client limit. It does not change model weights or allocate GPU memory.

Digital sovereignty concerns who can exercise control over digital
infrastructure and data (Pohle and Thiel, 2020). For a development team,
one decision is whether sending proprietary source code or requirements
to a third-party inference API is permitted. In a controlled study of 36
developers, participants using ChatGPT shared information at higher rates
than those using web search (Paz-Chen et al., 2026).

The extension sends document text to a loopback tokenizer. The agent
separately determines where prompts, code and retrieved pages go for
generation. A team that requires local processing must also check the
agent's provider, tool permissions, log retention and repository access.
A local tokenizer alone cannot enforce that policy.

[Install](#install-with-spec-kit) · [Run a review](#run-a-review) · [Inspect the evidence](#what-the-tests-establish)

## What changes in your project

**A default review changes files in your working tree.** Save your current
work before the first review. The extension divides Markdown at block
boundaries and verifies that joining the parts reproduces the source bytes.
For a document spanning multiple pages, the original path becomes a
Markdown index with relative links to numbered files next to it. Documents
that fit on one page remain unchanged.

For example, a long task list might become

```text
specs/001-library/
├── tasks.md                 generated navigation index
└── slices/
    └── tasks/
        ├── 001.md           editable source text
        └── 002.md           editable source text
```

**Edit the numbered parts. Never edit the generated index.** Run another
review after changes. Commit the index and all its parts together so a
fresh checkout can recover the document. The ignored local cache under
`.specify/.spec-slices/` has a different purpose. It holds review data and
may contain old text. Keep it private and out of Git.

**The model chooses which pages to request.** The extension locates
literal terms, serves the requested passages and records delivery. The
model interprets those passages, follows references and asks for additional
evidence. A lookup can miss an exception that uses different wording.

## Install with Spec Kit

Use Spec Kit 1.4.9 or later and Python 3.10+ available as `python3`. The
release includes the Markdown parser and its dependencies. From the root of
the target Spec Kit project, run the installation command and confirm the
source when prompted.

```sh
specify extension add --from https://github.com/claytonfraga/spec-slices/releases/download/v0.4.0/spec-slices-0.4.0.zip
specify extension info spec-slices
```

Review requires a trusted local, single-model llama-server offering
`/v1/models`, `/props` and `/tokenize`. The extension uses these routes for
metadata and token counts. It does not request generated answers. It tries
loopback port 8080 first and 18080 if the connection is refused. Set
`SPEC_SLICES_URL` in the agent environment to choose a specific server.

```sh
export SPEC_SLICES_URL=http://127.0.0.1:18080
```

The extension uses public Spec Kit commands and events. It has no
agent-specific runtime dependency. When the agent uses a different model,
the local tokenizer may report a different count.

### Task units and Pi

Install the unpacked distribution from the target workspace with
`specify extension add --dev /path/to/unpacked-extension --force`.
Copy `.specify/extensions/spec-slices/pi/spec-slices.ts` into
`~/.pi/agent/extensions/` and reload Pi. The adapter exports model metadata
for shell calls during the current session, including model switches. It
does not export credentials. Add this optional project configuration to
`.specify/spec-slices.json` for standalone use with Pi and small task pages.

```json
{"harness":"pi","limit":1800,"task_pages":true}
```

Outside Pi this profile resolves the selected provider and model from
Pi settings and models.json. Only a local HTTP llama-server is supported.
The Pi adapter also accepts a private IPv4 address assigned to a local
Linux interface, checked through iproute2. Explicit --url or SPEC_SLICES_URL
selects the original loopback workflow. Model identity is checked before
tokenization. The smaller of client and server context applies. With Pi,
the default reserve includes the output allowance plus 2,048 tokens.
Pass --used for a known conversation size when the harness lacks it.

Open top-level task items in tasks.md get independent parts. The command
`/speckit.spec-slices.task next` selects the first open task. Use
`python3 .specify/extensions/spec-slices/scripts/slices.py --task T010.1`
for one numbered unit. Commands read current source parts or restored files.
The task status belongs to the original checkbox. This view does not track
progress or mark work complete.

The optional feature file `task-units.json` maps each task ID to ordered
pairs of an action and a verifiable outcome, for example
`{"T010":[["Return a book","Check that the return receipt contains the title"]]}`.
For an E2E task with a story ID, the fallback uses matching scenario tags such as
@US7-return in .feature files below the feature folder and adds a full-suite check. Other tasks without a
mapping return the original item. Keep unit definitions aligned with the
requirements when renumbering tasks. The review budget covers each output
individually and does not limit the cumulative cost of an entire session.

### Upgrade

Save changes to the installed extension. If the installed version already
uses editable parts, restore the complete documents first as described
below. From the target project root, run

```sh
specify extension add --force --from https://github.com/claytonfraga/spec-slices/releases/download/v0.4.0/spec-slices-0.4.0.zip
specify extension info spec-slices
```

## How to use

**The first sync changes tracked Markdown files.** Start with a saved
baseline. Keep the entire generated directory, including the hidden
`.spec-slices` ownership file in each part folder. Commit it together
with the corresponding index. Do not run concurrent edits during a
conversion. Each document is staged separately. After an interrupted
workspace operation, inspect the Git changes before continuing.

### Run a review

Installation registers the workflow commands. After installation or
upgrade, reload the client so it can discover them. In Pi, request a
review with

```text
/speckit.spec-slices.sync
```

The equivalent terminal command runs from the target project root. Use
the same shell for subsequent examples.

```sh
SLICES=.specify/extensions/spec-slices/scripts/slices.py
MENU=$(python3 "$SLICES" --review)
printf '%s\n' "$MENU" | python3 -m json.tool
```

Progress goes to standard error. The JSON menu identifies the review and
maps logical document paths to page ranges. Stop if the command fails.
The review covers the active feature and shared Markdown in
`.specify/memory/`. If the feature is ambiguous, specify the directory
name under `specs/`, for example

```sh
MENU=$(python3 "$SLICES" --review --feature 001-library)
```

### Keep full documents available to native tools

Some scripts read checkboxes or sections directly from `tasks.md` or
`spec.md`. An index at the expected path cannot satisfy a parser that
expects the full text. **Restore before running such commands.** A workflow
may read the files before it dispatches a hook. If in doubt, restore
explicitly instead of relying on automatic event timing.

In Pi, run

```text
/speckit.spec-slices.restore
```

For offline restoration, run the CLI from the workspace root. It needs no
model server. It restores **all indexed documents** in the workspace,
including edits made to the numbered parts, and removes the generated
parts. Check the resulting files before proceeding.

```sh
python3 .specify/extensions/spec-slices/scripts/slices.py --restore
```

Run the native command or edit the complete documents. Then run `--review`
again to rebuild the indexed layout. For workflows that need the original
layout throughout, start with intact or restored documents and use

```sh
MENU=$(python3 "$SLICES" --review --keep-originals)
```

Use this option on each compatibility review. It does not restore an
existing indexed layout. An ordinary review can split documents again.
When committing a restored layout, stage the restored documents and removed
parts together. Review the staged diff before committing either layout.

### Find a reference, read a page and check delivery

Use the same shell session. This example looks up T010 and prints its page
numbers. Use an identifier present in your own specification.

```sh
ID=$(printf '%s\n' "$MENU" | python3 -c 'import json,sys; print(json.load(sys.stdin)["review_id"])')
python3 "$SLICES" --map T010 --review-id "$ID"
```

Replace 12 below with a page returned by the lookup. Page numbers belong
to a specific review and may change with the model, budget or documents.

```sh
PAGE=12
python3 "$SLICES" --page "$PAGE" --review-id "$ID"
python3 "$SLICES" --status --review-id "$ID"
```

Use `--quiet` to hide progress in scripts. Errors remain visible. Run
`python3 "$SLICES" --help` for all options. To highlight a literal in a
new menu, add `--focus FR-001` to `--review`. Highlighting keeps all
source ranges visible.

- `--map` locates identifiers or single-line literal text. If wording
  differs, try another term and inspect related sections. A search miss
  cannot establish that a rule is absent.
- `--page` returns one exact page. The model chooses what to read next.
  Check preambles, exceptions, cancellations and cross-file references.
- `--status` lists pages emitted and remaining for the review. Delivery
  does not prove that the model understood or applied a rule.

Keep the same configured model and server during a review. Request a new
menu if sources or settings change. Resolve errors before relying on a
partial review. Older scripts can still use `--find KEY` and
`--find KEY --read LIMIT` for standalone literal selection.

### Verify workflow delivery

Spec Kit registers restore before implementation and analysis. It registers
sync after specification, clarification, planning, task generation,
implementation and constitution updates. An analysis may leave full
documents in place. Run sync again when the analysis is finished. The host
must execute the registered commands. A printed hook announcement alone
cannot confirm execution. After a document change, check for a successful
refresh and a menu for the current sources. Each review ID has its own
delivery record. A stale ID must be replaced after a source change.

The extension does not intercept every file read. Restore before any
operation that expects the full Markdown at a source path, including
native maintenance scripts. The CLI can search indexed documents using
their reconstructed content. A tool that simply opens the path sees
the navigation index.

### Check coverage before implementation

An import task might name a field while a separate research note requires a
particular parser without mentioning the task. A literal lookup can find
the task and miss that decision. Inspect the sources required by the
workflow, request further evidence as needed and report unresolved conflicts.
The model remains responsible for interpreting the evidence. Mandatory
checks still apply even when the first page seems sufficient.

### Budget and limits

Use `--limit` with `--review` to set the per-page allowance. Supply
current usage only when the client can report it reliably.

```sh
python3 "$SLICES" --review --window 32768 --used 20000 --reserve 8192 --limit 1800
```

The example leaves 4,576 tokens at inventory time. Each page has a target
limit of 1,800 tokens including source labels. Agent formatting, tool
results and later messages consume additional space. Recheck the budget
as the conversation grows. Pass an updated `--used N` on each page request when available. If usage is unknown, a successful read cannot
guarantee that the conversation will fit. Use `--model` to require a
specific server ID. If an indivisible block cannot fit, resolve the budget
constraint before continuing.

## What the tests establish

In 0.3.0, three profiles recovered all 102,607 bytes across ten documents.
The 65,536-token profile with an 18,432-token reserve produced four indexes
and nine editable parts. The six other documents stayed intact. Actual
counts depend on the budget. We also verified sync and restore in an
isolated Pi workspace and restored a checkout without the review cache.

The [experiment record](experiments/results.md) covers ten documents.
Every original byte was recovered at both tested window limits. In a
separate targeted trial the model chose one page and correctly identified
two cancelled tasks. It was explicitly asked about those tasks. Whether
a full review preserves all correct decisions made by an unmodified
Spec Kit run with context compaction remains open.

These historical measurements do not establish acceptance of the 0.3.0
storage layout or guarantee automatic hook execution in every client.

### What a reader opens in version 0.3.0

The [layout experiment](experiments/managed.py) used one local server
reporting the model ID `Qwen4-35B-A3B` and a 65,536-token window. The
smaller windows were client limits on that server. The script set usage
to 5,400 tokens as a test input. Each profile started with a separate copy
of the same ten documents. The script counted the contents of each file
independently, then checked links, page ranges, a second review and offline
reconstruction against the source hashes.

The ten original paths held **27,694 tokens before conversion**. After
conversion, opening those paths returns a mix of indexes and unchanged
documents. The last column excludes subsequent reads of linked parts,
tool output and conversation framing.

| Client window | Reserve | Indexes | Editable parts | All pages | Index tokens | Tokens at all ten paths after conversion |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 65,536 | 18,432 | 4 | 9 | 15 | 572 | 6,700 |
| 24,576 | 8,192 | 8 | 31 | 33 | 1,503 | 2,592 |
| 16,384 | 5,500 | 8 | 45 | 47 | 1,842 | 2,931 |

The two smaller profiles divided eight documents each. At 16,384 tokens
the indexes needed more links, so reading the ten paths cost more than
at 24,576. The separate upgrade test with default reserve and unknown
usage produced 17 pages at 65,536 tokens.

### What entered the model and what it decided

The earlier [analysis replay](experiments/preserve.py) used Pi 1.10.0 with
tools disabled. The baseline supplied all ten files in sequence and let
Pi compact its history. An [external script](experiments/route.py)
selected passages using predefined keys for the comparison condition.
The model received those passages in one message. Both conditions used
the same analysis template and a 3,072-token response limit. The
[rubric](experiments/rubric.md) counted an item only when the report
supported every required component.

| Client window | Evidence supplied | Pi summaries | Final output tokens | Decision | Complete rubric items |
| ---: | --- | ---: | ---: | --- | ---: |
| 65,536 | All files | 0 | 1,930 | Correct issues before proceeding | 1/10 |
| 24,576 | All files | 2 | 2 | No report | Unscored |
| 24,576 | Script selection | 0 | 1,590 | Seek clarification | 1/10 |
| 16,384 | All files | 3 | 1,467 | Proceed | 0/10 |
| 16,384 | Script selection | 0 | 2,011 | Seek clarification | 1/10 |

At 16,384 tokens the selected passages exposed conflicts the baseline
missed, but omitted two cancelled tasks that the baseline identified.
At 24,576 the missing baseline report prevented a comparison of retained
findings. The full-window report also contained errors. Each condition
had one observation, and message counts differed. This replay cannot
establish equivalence or predict the quality of a completed implementation.

In a separate [paired input comparison](experiments/results.md), the
filter plan used 29,065 input tokens with all documents and 20,633 with
selected passages. The cross-document review used 28,425 and 28,566
respectively. Sending every slice added 141 tokens in that case.

### Delivery and interpretation

In the [0.2.0 delivery replay](experiments/evidence/coverage-0.2.0.jsonl),
requesting every page recovered all 49 declarations, 50 tasks and four
cancellations at both reduced limits. The labelled pages totalled 28,910
tokens at 16,384 and 28,543 at 24,576. Each page fit separately. The
combined pages exceeded both windows.

In the [navigation trial](experiments/evidence/navigation-0.2.0.json),
the model requested both named task IDs and selected page 36 of 47.
The three calls used 3,228 input and 54 output tokens in total. In a
separate 0.2.3 planning session the CLI emitted nine of 17 pages. An
unrequested page contained a design decision that the proposed plan
failed to reconcile. For implementation work, check applicable decisions
against the plan even when the requested passages arrived intact.

## Remove the extension

Restore all indexed sources while the extension is still installed. Verify
that the complete files include your latest edits. Only then remove the
extension.

```sh
python3 .specify/extensions/spec-slices/scripts/slices.py --restore
```

```sh
specify extension remove spec-slices
```

The ignored review cache may contain old documents. Keep it protected
and remove it when no reader needs it.

## Contribute

See [Contributing an experiment](experiments/CONTRIBUTING.md) for a
reproducible example and an evidence template. Contributors working from
a source checkout can run these checks from the extension directory after
installing the packages in requirements.txt.

```sh
python3 -m unittest discover -s tests
python3 tests/corpus.py
python3 tests/portability.py
sh tests/matrix.sh
```

The matrix checks registration and removal for Codex, Claude Code,
Antigravity and Pi configurations. Live agent behavior and end-to-end
token savings require [paired acceptance tests](specs/001-adaptive-slices/acceptance.md).

## Authorship and citation

Spec Slices was created by [Clayton Vieira Fraga Filho](https://github.com/claytonfraga).
Use the [citation metadata](CITATION.cff) to cite the software. When reporting an experiment, include the exact release or commit you tested.

## License

Spec Slices uses the [MIT License](LICENSE), the same license as
[GitHub Spec Kit](https://github.com/github/spec-kit/blob/main/LICENSE).
The license file retains the copyright notice for material from Spec Kit.

## References

Han H, Kim J, Yoo J, Lee Y, Hwang S-W (2024) ArchCode: incorporating software requirements in code generation with large language models. In: Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics, vol 1. Association for Computational Linguistics, Bangkok, pp 13520–13552. <https://doi.org/10.18653/v1/2024.acl-long.730> [SciSpace](https://scispace.com/papers/archcode-incorporating-software-requirements-in-code-2s9s0eo47mur)

Hsieh C-Y, Chuang Y-S, Li C-L, Wang Z, Le L, Kumar A, Glass J, Ratner A, Lee C-Y, Krishna R, Pfister T (2024) Found in the middle: calibrating positional attention bias improves long context utilization. In: Findings of the Association for Computational Linguistics: ACL 2024. Association for Computational Linguistics, Bangkok, pp 14982–14995. <https://doi.org/10.18653/v1/2024.findings-acl.890> [SciSpace](https://scispace.com/papers/found-in-the-middle-calibrating-positional-attention-bias-15ic19b3i7)

Jiang H, Wu Q, Lin C-Y, Yang Y, Qiu L (2023) LLMLingua: compressing prompts for accelerated inference of large language models. In: Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing. Association for Computational Linguistics, Singapore, pp 13358–13376. <https://doi.org/10.18653/v1/2023.emnlp-main.825> [SciSpace](https://scispace.com/papers/llmlingua-compressing-prompts-for-accelerated-inference-of-iyuifrklx1)

Kwon W, Li Z, Zhuang S, Sheng Y, Zheng L, Yu CH, Gonzalez J, Zhang H, Stoica I (2023) Efficient memory management for large language model serving with PagedAttention. In: Proceedings of the 29th Symposium on Operating Systems Principles. ACM, New York, pp 611–626. <https://doi.org/10.1145/3600006.3613165> [SciSpace](https://scispace.com/papers/efficient-memory-management-for-large-language-model-serving-2pddu49whw)

Liu NF, Lin K, Hewitt J, Paranjape A, Bevilacqua M, Petroni F, Liang P (2024) Lost in the middle: how language models use long contexts. Trans Assoc Comput Linguist 12:157–173. <https://doi.org/10.1162/tacl_a_00638> [SciSpace](https://scispace.com/papers/lost-in-the-middle-how-language-models-use-long-contexts-30zo74j48w)

Paz-Chen M, Lanir J, Ayalon O (2026) Google it or ask ChatGPT? Impact of software developers' information search practices on organisational information security. Behav Inf Technol 45(20):4964–4990. <https://doi.org/10.1080/0144929X.2026.2654495> [SciSpace](https://scispace.com/papers/google-it-or-ask-chatgpt-impact-of-software-developers-1gk7ikga3dff)

Pohle J, Thiel T (2020) Digital sovereignty. Internet Policy Rev 9(4):1–19. <https://doi.org/10.14763/2020.4.1532> [SciSpace](https://scispace.com/papers/digital-sovereignty-hpi38iylbokg)

Qian C, Liu W, Liu H, Chen N, Dang Y, Li J, Yang C, Chen W, Su Y, Cong X, Xu J, Li D, Liu Z, Sun M (2024) ChatDev: communicative agents for software development. In: Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics, vol 1. Association for Computational Linguistics, Bangkok, pp 15174–15186. <https://doi.org/10.18653/v1/2024.acl-long.810> [SciSpace](https://scispace.com/papers/chatdev-communicative-agents-for-software-development-28hnwafczgxf)

Sheng Y, Zheng L, Yuan B, Li Z, Ryabinin M, Chen B, Liang P, Ré C, Stoica I, Zhang C (2023) FlexGen: high-throughput generative inference of large language models with a single GPU. In: Proceedings of the 40th International Conference on Machine Learning. Proc Mach Learn Res 202:31094–31116. <https://proceedings.mlr.press/v202/sheng23a.html> [SciSpace](https://scispace.com/papers/flexgen-high-throughput-generative-inference-of-large-2z6xqnsn)
