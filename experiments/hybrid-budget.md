# Synthetic retrieval under fixed and proportional budgets

Run `python3 -B experiments/managed.py` from the checkout root. The script
generates a fresh [five-document fixture](synthetic.py) for each condition.
It uses the CLI's offline UTF-8 byte counter, simulated usage of 5,400 and
the default fixed or percentage policy. No inference or server is involved.

| Simulated window | Policy | Page limit | Review pages | Unique selected page bytes |
| ---: | --- | ---: | ---: | ---: |
| 16,384 | Fixed | 1,800 | 8 | 2,482 |
| 16,384 | Percentage | 600 | 15 | 1,305 |
| 24,576 | Fixed | 1,800 | 8 | 2,482 |
| 24,576 | Percentage | 737 | 13 | 1,447 |
| 65,536 | Fixed | 1,800 | 8 | 2,482 |
| 65,536 | Percentage | 1,966 | 7 | 2,671 |

Each row represents one run with Python 3.14.4. The script mapped T105,
T106, FR-001 and `Record 050` to three distinct pages. The final column
sums each matching page once, including its source label. It excludes
the review menu and map responses.

In all six runs, a repeat review preserved the physical indexes and parts.
Offline restoration recovered all 6,497 original bytes. In the largest
window, the percentage policy produced one fewer page and the three
matching pages contained 189 additional bytes. The result depends on
where the selected terms occur in the generated fixture.
