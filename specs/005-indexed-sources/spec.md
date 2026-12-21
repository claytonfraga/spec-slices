# Feature specification: Editable slices and navigable source indexes

**Author** · [Clayton Vieira Fraga Filho](https://github.com/claytonfraga)

The default review must replace a document spanning multiple pages with a
short Markdown index at its existing path. Adjacent numbered files hold
the authoritative bytes. Leave single-page sources intact. Never index a
generated part as an independent document. Retain logical paths in the CLI.

A second review must recognize existing indexes, include edits to their
parts, respect changes to the budget and refuse missing files, unexpected
content, edited indexes or unsafe paths. Publish only after validating
the complete review. Provide offline restoration for native operations
that parse Markdown directly, and a non-converting compatibility option.
Verify the full lifecycle with a disposable workspace and a real tokenizer.
