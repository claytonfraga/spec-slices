# Implementation plan

Index one feature and shared memory. Use the existing lossless divider and
local tokenizer. Pack adjacent source ranges into independently readable
pages. Address the manifest by content and isolate emission records by session. Check the
current snapshot, server identity and budget before returning any page.
Map user-provided literals to pages without ranking, rewriting or filtering.
Keep the agent in control of retrieval. Test separately for integrity,
workflow delivery, model navigation and semantic outcomes.

## Native workflow compatibility

Use the sync and restore commands through Spec Kit. In Pi these are
/speckit.spec-slices.sync and /speckit.spec-slices.restore. A native parser
can inspect source paths before its workflow hook runs. Restore explicitly
from the project root before those operations, then refresh with --review.
Use --review --keep-originals on intact documents when raw access is required.
Keep full-file checks and mandatory review coverage independent of navigation.
