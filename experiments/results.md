# Paired measurements on the 10-document fixture

**Author** · [Clayton Vieira Fraga Filho](https://github.com/claytonfraga)

The primary question is whether access to smaller passages preserves the work
product when a standard Spec Kit session has to compact its history.
For the historical runs, experiment scripts selected the evidence.
No result below demonstrates that a model using the 0.2.0 review menu
would independently select those pages. The table below diagnoses prompt construction only. A single observation
per cell cannot establish a population effect or equivalence.

Source revision 0e22d2e. Extension development revision 640e62e.
Pi 1.10.0, local Qwen4-35B-A3B, one 65,536-token server slot.
The first series used independent no-tool sessions, thinking off, configured
output limit 2,048. Inputs include cached tokens. No per-token time claims.

| Query | All input | Selected input | Direct file | All output | Selected output |
| --- | ---: | ---: | ---: | ---: | ---: |
| Filter plan | 29065 | 20633 | — | 517 | 1070 |
| Counter plan | 29076 | 23374 | — | 643 | 837 |
| Defined IDs | 28378 | 7263 | 7225 | 457 | 457 |
| Task status | 28388 | 6286 | 6248 | 352 | 559 |
| Cross-document review | 28425 | 28566 | — | 1284 | 1223 |

All 17 ordered slices reconstructed all 10 Markdown files. Both inventory
conditions found 49 declarations and classified 50 tasks correctly.
The direct-file control recovered the IDs but included unexpected prose.
The check accepts JSON with optional Markdown fences only. The semantic
recovery after rejecting the format is a separate exploratory observation.
The global review exposed conflicting counter definitions and test versions
in both conditions. Both contained unsupported version claims.
The direct-file controls show a 38-token overhead for slicing an entire
document. Sending every slice of every file added 141 tokens.

## Hook delivery

Each probe started in a disposable snapshot with the original analysis
template and stopped at a successful synchronization or eight tool results.
Read access was limited to the test workspace. The only permitted terminal
operation was the Python synchronization command. A later probe also allowed
a prefix changing to the same test directory. No write was permitted to
canonical sources. All source digests were unchanged.

| Probe | Original description | Explicit command in description |
| --- | ---: | ---: |
| Unassisted, direct command | 0/3 | 1/3 |
| Instructed to read hooks first | 0/1 | 1/1 |
| Unassisted, same-directory prefix accepted | 0/2 | 1/2 |

Success required a newly published index and successful tool execution.
One early command with a valid directory prefix was blocked by the guard.
The explicit description was an experimental condition in these probes. Version 0.2.0 now names the review command in the hook descriptions. Neither
configuration has demonstrated reliable unattended delivery.

## Primary outcome: preservation under a smaller client window

The server stayed at 65,536 tokens. A Pi 1.10.0 RPC profile constrained the
client to each window. It retained 600 recent tokens and reserved 8,192
tokens at 65,536 and 24,576 or 5,500 at 16,384. The configured maximum
response was 3,072 tokens. The original analysis template was expanded
after controlled evidence delivery. Tools were disabled. The full window
also returned an unsolicited preliminary report during evidence staging.
Only responses after the analysis command were assessed.

| Window | Strategy | Native summaries | Final output tokens | Result | Strict items |
| ---: | --- | ---: | ---: | --- | ---: |
| 65536 | original | 0 | 1930 | correct before proceeding | 1/10 |
| 24576 | original | 2 | 2 | no report | ineligible |
| 24576 | experimental selection | 0 | 1590 | clarify | 1/10 |
| 16384 | original | 3 | 1467 | proceed | 0/10 |
| 16384 | experimental selection | 0 | 2011 | clarify | 1/10 |

At 24,576 the first compaction was before the command. After a length
stop the client compacted again and the retry returned only an acknowledgment.
At 16,384 two compactions preceded the command and the third occurred
while recovering the final answer. This report missed genuine blockers.

The full-window review incorrectly counted 37 active FRs and nine cancelled
tasks. Treat it as a comparison, not a ground truth. Item 7 alone passed
all subchecks in each 1/10 result. The strict score is diagnostic. It
cannot capture differences in the many partially correct findings.

The external router refined its targets from 1024 to 256 and from 680 to
85. It retained 8,308 and 4,635 evidence tokens respectively. Both
selections included literal text from all ten files. Both recovered
counter, test framework, JDBC and logging conflicts. They omitted the
cancelled task rows T036 and T037, which the compacted 16,384 run had
correctly identified. Neither recovered the missing scenario 14, which
the original full-window analysis detected. Smaller-window selection
also incorrectly suggested duplicating schema checks from T009.

Two supplementary replays of the last summary alone produced reports
of 1,787 and 2,065 output tokens at 24,576 and 16,384 respectively.
Neither recovered the four-versus-two counter mismatch. These were fresh
sessions, not replacements for the failed or misleading original outputs.

**Decision: preservation is unproven.** Adoption requires complete
evidence retrieval, no new errors and repeatable results. The current
routing policy was supplied externally, the number of messages differed
and the model was not tested on implementation or regression outcomes.

## Version 0.2.0. Evidence delivery and a targeted navigation pilot

We tested two different predictions on the same ten documents. First, asking
for all pages should recover all 102,607 original bytes and each declaration
and task row. A single mismatch, oversized response or missing cancellation
would refute that prediction. The server reported Qwen4-35B-A3B and 65,536
tokens. The smaller windows are client caps. The supplied usage of 5,400
tokens is a controlled input. It is not measured chat history.

| Window | Reserve | Page allowance | Pages | Largest page | Total labelled tokens | Declarations | Tasks | Cancellations |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 16,384 | 5,500 | 5,484 | 47 | 706 | 28,910 | 49/49 | 50/50 | 4/4 |
| 24,576 | 8,192 | 10,984 | 33 | 1,052 | 28,543 | 49/49 | 50/50 | 4/4 |

Both byte comparisons passed. Each page fits separately. An exhaustive
replay exceeds either window in aggregate. This checks transport and cannot
establish that a single model interaction preserved all findings.

Second, we asked the model specifically about T036 and T037, two known
omissions. The model requested both literals, chose page 36 of 47 and
classified both as cancelled. We checked that both original lines appeared
in the returned evidence. The first response included a preface. We adapted
the parser to accept a single fenced JSON object and resumed with that
recorded response. The three isolated Pi calls used 3,228 input and 54
output tokens in total. The driver relayed model choices with tools disabled.
This was one targeted test with two related outcomes on one page. It did
not test spontaneous discovery, native hook execution or full equivalence.
The earlier failures remain part of the acceptance record.

## Field observation of partial coverage in 0.2.3

In one user-directed planning session, the agent reported adequate coverage.
The review receipts confirmed that the CLI had emitted nine distinct pages
out of seventeen. An unrequested research page contained an explicit design
decision. The proposed plan chose a different mechanism without reconciling
that decision. Independent byte comparisons verified that all ten original
documents were recoverable, including the omitted passage.

This is a single observation without a paired control. Receipts describe
distinct emitted pages only. Direct reads, repeated reads and what the model
retained cannot be inferred from those receipts. The observation contradicts
a claim of complete evidence coverage in that plan. It cannot establish a
general error rate or attribute the omission to a particular component.

## Version 0.3.0. Physical indexes and offline recovery

We tested whether replacing a source with an index preserves the original
bytes and leaves a recoverable checkout. The ten-document snapshot contained
102,607 bytes. We ran the local Qwen4-35B-A3B tokenizer with a reported
capacity of 65,536 tokens, fixed usage of 5,400 and three client profiles.
Each run used a separate temporary copy. Counts below sum independently
tokenized file contents. They exclude chat framing, tool output and any
subsequent page reads.

| Window | Reserve | Divided files | Editable parts | All pages | Tokens in divided files before | Tokens in their indexes | Tokens at all ten original paths after |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 65,536 | 18,432 | 4 | 9 | 15 | 21,566 | 572 | 6,700 |
| 24,576 | 8,192 | 8 | 31 | 33 | 26,605 | 1,503 | 2,592 |
| 16,384 | 5,500 | 8 | 45 | 47 | 26,605 | 1,842 | 2,931 |

Initially all ten paths held 27,694 tokens. The page count includes
unchanged single-page documents. More parts added navigation overhead
at the smaller limit. Each run verified the relative links, exact page
reconstruction, literal lookup, delivery status, unchanged repeat review
and offline restoration of all ten source hashes. The offline harness
rejected socket activity. The first harness attempt lacked the scripts
directory on its module search path. We fixed that setup before measuring.

In a separate Pi workspace we invoked the sync and restore prompts with
the default budget. Pi executed both shell commands. Restored files matched
the source copy. The test guard blocked an additional shell status probe.
In a separate Git clone without a review cache, restoration with the CLI
recovered all 50 task rows. Spec Kit's prerequisite check passed when
the fixture's feature directory was supplied explicitly.

These tests establish document recovery for the tested cases. They do not
measure end-to-end answer quality or the cost of a complete conversation.

The published upgrade from 0.2.3 to 0.3.0 was exercised in a separate
Pi-configured workspace. Both prompts and eight hook entries were present.
With the default 65,536-token server window, default reserve and unknown
conversation usage, the review produced 17 pages. Four indexes referenced
11 editable parts, and six sources remained intact. Offline restoration
recovered the exact files. A second restore reported zero changes. The
different reserve explains why the initial 65,536-token profile above
used a different page count.
