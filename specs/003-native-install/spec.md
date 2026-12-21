# Feature specification: Native installation

**Author** · [Clayton Vieira Fraga Filho](https://github.com/claytonfraga)

A user in an initialized workspace installs a public release through one
Spec Kit command. The archive includes the Markdown parser and its licenses.
Installation requires no clone, package manager or per-agent configuration.
The runtime must work without Python site packages. Use the configured
loopback URL first. Without an override, try port 8080 and fall back to
18080 only on connection refusal. Reject ambiguous models and do not send
source text during discovery. Validate installation, reading and removal
in disposable workspaces. Keep the earlier source installation for developers.
