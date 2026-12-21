# Validation record

**Author** · [Clayton Vieira Fraga Filho](https://github.com/claytonfraga)

Spec Kit 1.4.9, extension 0.1.0, 2026-12-20.

- 38 unit tests passed, including late edits, malformed tokenizer output,
  bounded selection and probe volume for 800 Markdown items.
- 576 deterministic combinations of Markdown structure, line endings,
  target size and final newline passed byte reconstruction and block checks.
- Renaming the fixture domain and identifiers preserved the 20 and 120
  part layouts at 8,192 and 2,048 simulated units respectively.
- Codex, Claude Code, Antigravity and Pi configurations registered all eight
  hooks and removed the generated entry after uninstallation.

A separate sample project contained a copy of the development specification,
plan, tasks and acceptance protocol plus the initialized constitution. The
installed command used Qwen4-35B-A3B with 65,536 configured tokens. The
test checked the model and window before and after each scenario.

| Effective window | Simulated use | Target | Parts | Largest | Exact files |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 65536 | unknown | 2730 | 5 | 738 | 5/5 |
| 8192 | unknown | 341 | 8 | 314 | 5/5 |
| 65536 | 46000 | 1104 | 5 | 738 | 5/5 |

The second row caps capacity on the client. The third reserves 18,432 tokens.
The experiment allowed only model lookup, properties and tokenization.
A separate bounded read returned FR-001 and reported unknown live usage.
No live answer quality or task-level savings claim follows from this test.
See [acceptance protocol](acceptance.md).
