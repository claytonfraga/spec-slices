# Feature specification: Console feedback

**Author** · [Clayton Vieira Fraga Filho](https://github.com/claytonfraga)

When a shell captures standard output, the operator still needs to know
whether the command started, which server model was detected, what remains
and how to continue. Send flushed, line-oriented progress to standard error.
Keep the JSON and document bytes on standard output unchanged. Do not print
search terms, document content or credentials in progress messages.

Cover review, map, page, status, sync, find and read. Report successful
completion only after output is flushed. Support quiet automation. Preserve
errors and nonzero exit codes. Test subprocesses with redirected streams,
unknown usage, failed tokenization and invalid flags. Shell assignments and
directory changes never invoke the extension.
