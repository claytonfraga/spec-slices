# Hybrid budget replay on gestao-usuarios

At 98,304 tokens, both ratios hit the 2,400-token ceiling. Their reviews contained five fewer pages than the fixed policy, yet reading the selected evidence cost 4,349 more page tokens. At 32,768, the 3% policy used the fewest page tokens. All 12 runs returned the three expected task or unit IDs and all 14 search literals.

| Effective window | Policy | Budget | Review pages | Unique reads | Duplicate hits skipped | Page tokens | Map tokens | Task tokens |
|---:|:---|---:|---:|---:|---:|---:|---:|---:|
| 32,768 | Fixed | 1,800 | 89 | 7 | 10 | 9,337 | 122 | 855 |
| 32,768 | 3% | 983 | 104 | 8 | 9 | 5,959 | 1,509 | 1,151 |
| 32,768 | 10% | 2,400 | 84 | 8 | 9 | 13,686 | 1,535 | 1,157 |
| 49,152 | 3% | 1,474 | 92 | 9 | 8 | 10,123 | 1,523 | 1,154 |
| 65,536 | 3% | 1,966 | 86 | 9 | 8 | 13,621 | 1,522 | 1,154 |
| 98,304 | Fixed | 1,800 | 89 | 7 | 10 | 9,337 | 122 | 855 |
| 98,304 | 3% | 2,400 | 84 | 8 | 9 | 13,686 | 1,535 | 1,157 |
| 98,304 | 10% | 2,400 | 84 | 8 | 9 | 13,686 | 1,535 | 1,157 |

Changing the window had no effect on the fixed or 10% results. At 32,768 the largest page read under 10% contained 2,358 tokens. Percentage mode included budget diagnostics in each JSON response, which added substantial overhead across 14 map calls.

## Method and limits

Each run started from a fresh copy of the restored feature (14 Markdown files), with task pages enabled, Pi settings for 512 output tokens, a 98,304-token slot, `--used 0` and the indicated `--window`. The offline CLI replay replaced the endpoint with local llama.cpp vocabulary-only counting for Qwen4-35B-A3B UD-Q4_K_M, without special tokens. Counts matched all 89 stored baseline page bodies.

After `--review`, the replay requested these tasks and ran `--map` once per literal. It fetched each matching page once per review and checked the returned bytes for each literal.

- `--task resume` returned T003a.1. Queries were `**RNF-020**`, `**RNF-021**`, `SPRING_THREADS_VIRTUAL_ENABLED=false` and `jdk.VirtualThreadPinned`.
- `--task T010` used `**FR-002**`, `**FR-003**`, `**FR-031**` and `Medir inatividade real`.
- `--task T012.2` used `**FR-025**`, `**RNF-017**`, `**RNF-018**`, `**RNF-019**`, `### WebSocket /api/ws/contagem` and `WebSocketConfigurer`.

Token columns sum individual stdout responses, including page labels. They exclude the menu, budget inspection, prompts and tool wrappers. Deduplication was scripted. The replay measured retrieval only. No Pi inference ran, so diagnosis quality, spontaneous rereads and compactions remain unmeasured.
