# Implementation plan

Index one feature and shared memory. Use the existing lossless divider and
local tokenizer. Pack adjacent source ranges into independently readable
pages. Address the manifest by content and isolate emission records by session. Check the
current snapshot, server identity and budget before returning any page.
Map user-provided literals to pages without ranking, rewriting or filtering.
Keep the agent in control of retrieval. Test separately for integrity,
workflow delivery, model navigation and semantic outcomes.
