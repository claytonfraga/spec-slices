// Pi's shell tools inherit the current context. Never export provider keys or headers.
import { existsSync } from "node:fs"
import { homedir } from "node:os"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent"

const bundled = fileURLToPath(new URL("../scripts/slices.py", import.meta.url))
const personal = join(homedir(), ".pi/agent/spec-slices/scripts/slices.py")
const project = ".specify/extensions/spec-slices/scripts/slices.py"
// Package installs use their matching runtime. Standalone adapters use an installed copy.
const script = existsSync(bundled) ? bundled : existsSync(personal) ? personal : project
const guidance = join(dirname(script), "../guidance/requirements.md")
const cli = "python3 -B '" + script.replaceAll("'", "'\\''") + "'"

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
    } catch { /* Use the session budget without a local tokenizer endpoint. */ }
    const compaction = pi.getSettings?.()?.compaction
    const reserve = compaction?.modelOverrides?.[model.provider + "/" + model.id]?.reserveTokens
      ?? compaction?.reserveTokens
    const used = ctx.getContextUsage?.()?.tokens
    process.env.SPEC_SLICES_PI = JSON.stringify({
      model: model.id, provider: model.provider, url,
      parentCodex: process.env.CODEX_THREAD_ID || process.env.CODEX_SESSION_ID || null,
      window: model.contextWindow, output: model.maxTokens,
      reserve: reserve != null && Number.isSafeInteger(reserve) && reserve >= 0 ? reserve : undefined,
      used: used != null && Number.isSafeInteger(used) && used >= 0 ? used : null,
    })
  }

  async function assess(ctx: ExtensionContext, signal = ctx.signal) {
    if (!ctx.isProjectTrusted?.()) throw Error("Use Spec Slices em um projeto confiável.")
    signal?.throwIfAborted()
    update(ctx)
    const result = await pi.exec("python3", ["-B", script, "--assess", "-q"], {
      cwd: ctx.cwd, signal, timeout: 30000, maxBuffer: 65536,
    })
    if (result.killed || result.truncated) throw Error("Avaliação interrompida ou resposta muito longa.")
    if (result.code !== 0) throw Error(result.stderr.trim() || "Falha na avaliação.")
    const report = JSON.parse(result.stdout)
    if (!["fits", "slice", "unknown", "empty"].includes(report?.status) ||
        typeof report.message !== "string" || !report.message.trim()) {
      throw Error("Resposta de avaliação inválida.")
    }
    return report
  }

  pi.registerCommand("slice-assess", {
    description: "Avalie se a especificação cabe no contexto atual sem alterar arquivos.",
    async handler(args, ctx) {
      if (args.trim()) return ctx.ui.notify("Use /slice-assess sem argumentos.", "warning")
      try {
        const report = await assess(ctx)
        ctx.ui.notify(report.message, ["unknown", "empty"].includes(report.status) ? "warning" : "info")
      } catch (error) {
        ctx.ui.notify(String(error), "warning")
      }
    },
  })

  pi.registerTool({
    name: "spec_slices_assess",
    label: "Spec Slices",
    description: "Use for Spec Slices context sizing. Read-only. Relay the message to the user. A fit says nothing about requirements acceptance.",
    parameters: { type: "object", properties: {}, additionalProperties: false } as unknown as
      Parameters<ExtensionAPI["registerTool"]>[0]["parameters"],
    async execute(_call, _input, signal, _update, ctx) {
      const report = await assess(ctx, signal)
      return { content: [{ type: "text", text: JSON.stringify(report) }], details: report }
    },
  })

  pi.registerCommand("slice-budget", {
    description: "Show the current context and slice budget. Use /slice-budget explain for details.",
    async handler(args, ctx) {
      const option = args.trim()
      if (!ctx.isProjectTrusted?.() || (option && option !== "explain")) {
        ctx.ui.notify("Use /slice-budget or /slice-budget explain in a trusted project.", "warning")
        return
      }
      try {
        update(ctx)
        const argv = ["-B", script, "--budget"]
        if (option) argv.push("--explain")
        const result = await pi.exec("python3", argv, {
          cwd: ctx.cwd, signal: ctx.signal, timeout: 30000, maxBuffer: 65536,
        })
        if (result.killed || result.truncated || result.code !== 0) {
          ctx.ui.notify(result.stderr?.trim() || "Spec Slices budget unavailable.", "warning")
          return
        }
        const b = JSON.parse(result.stdout)
        const lines = [
          `Slice budget: ${b.slice_budget ?? "unknown"} tokens (${b.mode ?? "unknown"})`,
          `Context: ${b.effective_ctx ?? "unknown"} effective, ${b.server_slot_ctx ?? "unknown"} per slot, ${b.client_ctx ?? "unknown"} client`,
          `Used: ${b.used_tokens ?? "unknown"}, reserved: ${b.reserve_budget ?? "unknown"}, available: ${b.available_ctx ?? "unknown"}`,
          `Limited by: ${b.limiting_factor ?? "unknown"}`,
        ]
        if (option && b.explanation) {
          lines.push(`Harness reserve: ${b.harness_reserve ?? "unknown"}`)
          lines.push(JSON.stringify(b.explanation, null, 2))
        }
        ctx.ui.notify(lines.join("\n"), "info")
      } catch {
        ctx.ui.notify("Spec Slices budget unavailable.", "warning")
      }
    },
  })
  pi.registerCommand("slice-verify", {
    description: "Run the locally approved checks for a unit, e.g. /slice-verify T003.1",
    async handler(args, ctx) {
      const id = args.trim()
      if (!ctx.isProjectTrusted?.() || !ctx.isIdle() || !/^(?:S[0-9]+|T[0-9]+[A-Za-z]*(?:-[A-Za-z0-9]+)*)(?:\.[1-9][0-9]*)?$/.test(id)) {
        ctx.ui.notify("Use /slice-verify UNIT in an idle, trusted project.", "warning")
        return
      }
      try {
        const result = await pi.exec("python3", ["-B", script, "--verify-unit", id], {
          cwd: ctx.cwd, signal: ctx.signal, timeout: 315000, maxBuffer: 65536,
        })
        if (result.killed || result.truncated) throw Error("Verification interrupted or output too large")
        const output = result.stdout.trim() || result.stderr.trim()
        ctx.ui.notify(output || "Spec Slices: no verification result.", result.code === 0 ? "info" : "warning")
      } catch (error) {
        ctx.ui.notify("Spec Slices verification did not finish: " + String(error), "warning")
      }
    },
  })
  pi.on("before_agent_start", event => {
    if (event.messageType !== "user" || !/\bspec[- ]slices\b/i.test(event.prompt)) return
    return {
      systemPrompt: event.systemPrompt +
        "\nFor Spec Slices context sizing, use spec_slices_assess and relay its message. " +
        "If it fits, tell the user they can develop without slicing. This does not certify requirements. " +
        "CLI: " + cli + " --assess. To review oversized sources use --review --keep-originals. " +
        "Follow prev:N and next:N with --page N --review-id ID in source order. " +
        "Use --task ID for an exact task or unit and --facts ID for literal task declarations only. " +
        "Apply the installed requirements policy at " + JSON.stringify(guidance) +
        " to relevant requirements and evidence. Respect project approvals and requirements.acceptance_automation.",
    }
  })
  pi.on("session_start", (_, ctx) => update(ctx))
  pi.on("session_compact", (_, ctx) => update(ctx))
  pi.on("model_select", (event, ctx) => update(ctx, event.model))
  pi.on("tool_call", (event, ctx) => { if (event.toolName === "bash") update(ctx) })
  pi.on("user_bash", (_, ctx) => update(ctx))
  pi.on("session_shutdown", () => { delete process.env.SPEC_SLICES_PI })
}
