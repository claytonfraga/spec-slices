# Synthetic replay results

One [offline run](README.md#offline-replay) with Python 3.14.4 used five
generated Markdown files totalling 6,497 bytes. The initial manifest had
seven ordered blocks. Both copies matched and every source reconstructed
byte for byte.

The source inventory contained four definitions and seven tasks. Four tasks
were pending, one complete and two cancelled. Both the selected passages
and the exhaustive reviews contained all four definitions and seven task
lines, including both cancellations.

| Simulated window | Page allowance | Full review pages | Labelled review bytes | Selected packet bytes |
| ---: | ---: | ---: | ---: | ---: |
| 16,384 | 5,484 | 6 | 6,782 | 1,672 |
| 24,576 | 10,984 | 5 | 6,718 | 2,001 |

Each full review recovered 6,497 source bytes. The other totals include
source labels. The selected packets omit most generated sample records.
The router knew the literal queries before selection. Each run used a
UTF-8 byte counter, a simulated usage of 5,400 and reserves of 5,500 and
8,192 respectively.

The initial coverage reader rejected continuation links in page headers.
The reader now accepts both labelled forms and still verifies the byte
range of every page. The table reports the successful rerun.

This demonstration measures transport on a synthetic fixture. It supplies
no model accuracy, compaction or production workload measurements. The
previous private corpus and its measurements are excluded because they
cannot be reproduced from this checkout.
