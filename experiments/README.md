# Full corpus experiment

**Author** · [Clayton Vieira Fraga Filho](https://github.com/claytonfraga)

New contributors can start with the [experiment guide](CONTRIBUTING.md).
It includes a synthetic example, controls and a pull request template.

The paired runs test prompt construction separately from hook delivery.
The historical replay gives the model evidence chosen by an external
experiment script. It does not exercise the model-directed review in 0.2.0.
In a live review the model chooses pages from the menu, maps literal
references, reads the text and decides what else to inspect.
No source documents, credentials or transcripts belong in Git. Work with
authorized local copies only, under the ignored .validation/ directory.

## Inputs

Create base/ and slices/ as disposable copies of the same feature revision.
Copy specs/, .specify/ and .pi/ into each. Initialize a local Git repository
in each copy and install the extension only in slices/. From slices/ run

    python3 .specify/extensions/spec-slices/scripts/slices.py > ../sync.json

Run full.py from the parent of the two copies. It checks source coverage
and ordered reconstruction, then writes E.txt through L.txt. This benchmark
expects one feature, a bold bullet definition for each FR, RNF and SC, and
task markers with strikethrough or a tilde for cancellations. Adapt the
scoring oracle before using different conventions.

## Conditions

Use the same isolated Pi model profile and provider for all calls. Set
PI_CODING_AGENT_DIR to a private configuration directory with a local
provider and no credentials for other providers. Set the provider and
model through PI_PROVIDER and PI_MODEL. Run run.sh from the same directory.
The experiment uses a single model slot sequentially and generates answers.
Do not run it while that slot is needed by another session.

- E and F ask for the exact inventory of definition identifiers.
- G and H ask for every task state. A cancellation overrides a check mark.
- I and J ask for a cross-document review covering all stories and eight topics.
- K and L repeat each inventory query with only the relevant original file. These controls were added after the first pairs.
- E, H and I include all original documents. F and G route the query to
  one entire document. J uses every slice in order with source labels.

Run score.py from the same directory. It accepts optional Markdown JSON fences,
counts missing, extra and repeated identifiers, and compares states by task ID.
Review I and J against original contracts and decisions, separately from the
machine checks. A and B (session filter), C and D (notification counters)
are optional pilot transcripts. The pilot used explicit literal keys and
retained the full constitution, application configuration and backend POM.

Do not extrapolate a reduction in a single prompt to a full workflow. The
benchmark supplies relevant document names externally. It cannot measure how a model chooses pages or how well it implements a task. See results.md for the observed limits.

## Preservation replay

The primary outcome is preservation of correct findings under a reduced
window. The token benchmark above is diagnostic. Use the same isolated
directories and model profile as the paired experiment. The agent/models.json
file must describe exactly one local provider and model. Do not commit it.
The script uses the Pi RPC interface, manually stages evidence, then expands
the original /speckit.analyze prompt. It disables tools and leaves automatic
compaction enabled. Run all experiments sequentially in the same test root.

    python3 /path/to/experiments/preserve.py original 24576
    python3 /path/to/experiments/preserve.py original 65536
    python3 /path/to/experiments/preserve.py original 16384
    python3 /path/to/experiments/route.py
    python3 /path/to/experiments/preserve.py parts 16384
    python3 /path/to/experiments/preserve.py parts 24576
    python3 /path/to/experiments/trace.py

The routing experiment uses a local keys.json mapping each source basename
to a list of literal terms. Set SPEC_SLICES_URL to the local server.
The query dictionary is an input to the experiment. It is not learned from
test outputs. The router re-splits the installed extension's files using
the same splitter and a decreasing target until all selected evidence fits.
The original byte ranges are concatenated with source labels and offsets.
The external controller belongs only to this benchmark. The extension
does not choose queries or infer dependencies. Test full workflow
equivalence with the model choosing its own follow-up reads.

With the authorized fixture in base/, restore_queries.py rebuilds keys.json
using byte ranges and refuses different source digests. No source text is
stored in the mapping. Run this before route.py if keys.json is absent.
For supplementary replays use preserve.py summary 24576 and summary 16384
after the original logs exist. The final summary is supplied without
retained dialogue. Keep this outcome separate from native retries.

For the 0.2.0 replay, install the extension into the isolated slices workspace.
Run coverage.py from .validation/live with SPEC_SLICES_URL set and the two
earlier selected-*.json control files present. It compares all returned pages
with base/ and reads no generated answers. navigation.py uses the isolated
agent profile and local endpoint on port 18080. It creates navigation/ for a
single run. Use --resume only for the same recorded prompts. Private source
documents and raw model transcripts stay outside version control.

Run `python3 -B experiments/managed.py` from the repository root with
the private ten-document fixture under `.validation/live/base/` and a
local llama-server. The script creates temporary copies, validates indexes,
checks every page and attempts restoration with network access disabled.
The public integration tests in `extension/tests/test_managed.py` use
synthetic documents and require no private fixture.
