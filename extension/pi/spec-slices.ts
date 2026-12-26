// Pi launches shell tools as children of this process. Never export headers or keys.
import { createHash } from "node:crypto"
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent"

export default function (pi: ExtensionAPI) {
  function update(ctx: ExtensionContext, model = ctx.model) {
    delete process.env.SPEC_SLICES_PI
    if (!model) return
    let url = ""
    try {
      const base = new URL(model.baseUrl)
      if (base.protocol === "http:" && !base.username && !base.password &&
          !base.search && !base.hash && /^\/(v1\/?)?$/.test(base.pathname)) {
        url = base.origin
      }
    } catch { /* Python will refuse an unsupported active provider. */ }
    process.env.SPEC_SLICES_PI = JSON.stringify({
      model: model.id, provider: model.provider, url,
      window: model.contextWindow, output: model.maxTokens,
      used: ctx.getContextUsage()?.tokens ?? null,
    })
  }
  pi.on("before_agent_start", event => {
    if (event.messageType !== "user" || !/\bspec[- ]slices\b/i.test(event.prompt)) return
    return {
      systemPrompt: event.systemPrompt +
        "\nWhen asked to implement the Spec Slices queue, inspect the first open task with " +
        "python3 .specify/extensions/spec-slices/scripts/slices.py --task resume. " +
        "For a verified prior unit, add --after UNIT --evidence FILE using current project evidence. " +
        "Work on one unit at a time and record its check, evidence and next ID. " +
        "Honor explicit selectors, scope and project validation rules.",
    }
  })
  // Track successful task inspections only within the current agent run.
  // Hash read results so that files, ranges and changed content remain distinct.
  const reads = new Map<string, number>()
  let inspectingTask = false
  pi.on("agent_start", () => {
    reads.clear()
    inspectingTask = false
  })
  pi.on("tool_result", event => {
    if (event.isError) return
    if (event.toolName === "bash" && typeof event.input.command === "string" &&
        /\bslices\.py["']?\s+--task\s+/.test(event.input.command)) {
      inspectingTask = true
      return
    }
    if (!inspectingTask) return
    if (event.toolName === "edit" || event.toolName === "write") {
      reads.clear()
      return
    }
    if (event.toolName !== "read" || event.content.some(part => part.type !== "text")) return
    const key = createHash("sha256").update(JSON.stringify([event.input, event.content])).digest("hex")
    const count = (reads.get(key) ?? 0) + 1
    reads.set(key, count)
    if (count === 3) {
      return {
        content: [...event.content, {
          type: "text" as const,
          text: "Spec Slices: third identical read. Use the current unit check to produce evidence. " +
            "If blocked, name the missing fact and the next targeted test before reading again.",
        }],
        structuredContent: event.structuredContent,
      }
    }
  })
  pi.on("session_start", (_, ctx) => update(ctx))
  pi.on("model_select", (event, ctx) => update(ctx, event.model))
  pi.on("tool_call", (event, ctx) => { if (event.toolName === "bash") update(ctx) })
  pi.on("user_bash", (_, ctx) => update(ctx))
  pi.on("session_shutdown", () => { delete process.env.SPEC_SLICES_PI })
}
