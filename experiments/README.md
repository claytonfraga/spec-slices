# Full corpus experiment

The paired runs test prompt construction separately from hook delivery.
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
benchmark supplies relevant document names externally. It measures neither
automatic retrieval nor coding success. See results.md for the observed limits.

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
This external controller is experimental. Automatic query discovery and
full workflow equivalence remain open requirements.

With the authorized fixture in base/, restore_queries.py rebuilds keys.json
using byte ranges and refuses different source digests. No source text is
stored in the mapping. Run this before route.py if keys.json is absent.
For supplementary replays use preserve.py summary 24576 and summary 16384
after the original logs exist. The final summary is supplied without
retained dialogue. Keep this outcome separate from native retries.
