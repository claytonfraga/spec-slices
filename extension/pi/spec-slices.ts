// Pi launches shell tools as children of this process. Never export headers or keys.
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
  pi.on("session_start", (_, ctx) => update(ctx))
  pi.on("model_select", (event, ctx) => update(ctx, event.model))
  pi.on("tool_call", (event, ctx) => { if (event.toolName === "bash") update(ctx) })
  pi.on("user_bash", (_, ctx) => update(ctx))
  pi.on("session_shutdown", () => { delete process.env.SPEC_SLICES_PI })
}
