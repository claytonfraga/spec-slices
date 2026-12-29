// Pi launches shell tools as children of this process. Never export headers or keys.
import { createHash } from "node:crypto"
import { existsSync, lstatSync, mkdtempSync, readFileSync, realpathSync } from "node:fs"
import { homedir, tmpdir } from "node:os"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent"

type Assignment = { story: string, task: string, paths: string[] }
type Worker = Assignment & { cwd: string, branch: string, provider: string, model: string, url: string }
const bundled = fileURLToPath(new URL("../scripts/slices.py", import.meta.url))
const personal = join(homedir(), ".pi/agent/spec-slices/scripts/slices.py")
const project = ".specify/extensions/spec-slices/scripts/slices.py"
// Package installs use their matching runtime. Standalone adapters use an installed copy.
const script = existsSync(bundled) ? bundled : existsSync(personal) ? personal : project
const guidance = [
  join(dirname(bundled), "../guidance/requirements.md"),
  join(homedir(), ".pi/agent/spec-slices/guidance/requirements.md"),
  join(process.cwd(), ".specify/extensions/spec-slices/guidance/requirements.md"),
].find(existsSync) ?? join(dirname(script), "../guidance/requirements.md")
const guidanceText = existsSync(guidance) ? readFileSync(guidance, "utf8") : ""
const conflict = "On a closure conflict stop, show both sources and ask the user to resolve the queue or release classification. Never bypass acceptance. "
const resume = "python3 '" + script.replaceAll("'", "'\\''") + "' --task resume"
const readTools = ["read", "find", "grep", "ls"]

function literal(path: unknown): path is string {
  return typeof path === "string" && path.split("/").every(part =>
    /^[a-zA-Z0-9_.-]+$/.test(part) && ![".", "..", ".git"].includes(part.toLowerCase()))
}

function contains(root: string, path: string) {
  return path === root || path.startsWith(root + "/")
}

function independent(pair: Assignment[]) {
  if (!Array.isArray(pair) || pair.length !== 2) return false
  for (const item of pair) {
    if (!item || typeof item.story !== "string" || typeof item.task !== "string") return false
    if (!/^[a-zA-Z0-9_-]+$/.test(item.story) || !/^T[0-9]+[A-Za-z]*(?:-[A-Za-z0-9]+)*$/.test(item.task)) return false
    if (!Array.isArray(item.paths) || !item.paths.length || item.paths.some(p => typeof p !== "string")) return false
    item.paths = item.paths.map(path => path.replace(/\/$/, ""))
    if (!item.paths.every(literal)) return false
  }
  const [a, b] = pair
  return a.story !== b.story && a.task !== b.task &&
    !a.paths.some(p => b.paths.some(q => contains(p, q) || contains(q, p)))
}

// Start children read-only. Only this adapter can activate writes after checking
// the resolved model, worktree and scope. No shell, MCP or nested dispatch.
function restrictWorker(pi: ExtensionAPI, worker: Worker) {
  function matches(ctx: ExtensionContext) {
    return realpathSync(ctx.cwd) === worker.cwd && ctx.model?.provider === worker.provider &&
      ctx.model.id === worker.model && ctx.model.baseUrl === worker.url
  }
  pi.on("session_start", (_, ctx) => {
    if (matches(ctx)) pi.setActiveTools([...readTools, "edit", "write"])
    else ctx.shutdown()
  })
  pi.on("tool_call", (event, ctx) => {
    const block = { block: true, reason: "Outside the assigned Spec Slices worktree or scope." }
    if (!matches(ctx)) return block
    const writing = event.toolName === "edit" || event.toolName === "write"
    if (!writing && !readTools.includes(event.toolName)) return block
    const path = "path" in event.input ? event.input.path : undefined
    if (!writing && (path === undefined || path === ".")) return
    if (!literal(path) || (writing && !worker.paths.some(root => contains(root, path)))) return block
    let cursor = worker.cwd
    try {
      for (const part of path.split("/")) {
        cursor = join(cursor, part)
        const stat = lstatSync(cursor, { throwIfNoEntry: false })
        if (stat?.isSymbolicLink() || (stat?.isFile() && stat.nlink > 1)) return block
      }
    } catch { return block }
  })
}

async function dispatch(pi: ExtensionAPI, ctx: ExtensionContext) {
  const serial = "Spec Slices: use one agent and run " + resume + ". " + conflict +
    "Apply the installed requirements policy at " + guidance + " by default, reading only relevant guidance for the active unit. " +
    "Keep requirements observable, source-linked and verifiable. Apply readiness and evidence-based completion. Honor requirements.acceptance_automation (default required), resolve ambiguity from project sources, preserve choice of valid tools and order, and treat declarations as non-evidence."
  if (!ctx.isProjectTrusted?.() || !ctx.model || process.platform !== "linux") return serial
  const { provider, id: model, baseUrl: url } = ctx.model
  const execute = async (command: string, args: string[], cwd = ctx.cwd, timeout = 30000) => {
    ctx.signal?.throwIfAborted()
    const result = await pi.exec(command, args, { cwd, timeout, maxBuffer: 65536, signal: ctx.signal })
    if (result.code !== 0 || result.killed || result.truncated) throw Error(command + " failed")
    return result.stdout.trim()
  }
  const workers: Worker[] = []
  try {
    if (!JSON.parse(process.env.SPEC_SLICES_PI || "{}").url) return serial
    const git = (...args: string[]) => execute("git", args)
    const base = await git("rev-parse", "--verify", "HEAD")
    if (await git("rev-parse", "--show-prefix") || await git("status", "--porcelain")) {
      return serial + " Parallel work requires a clean repository root."
    }
    const help = await execute("pi", ["--offline", "--no-approve", "--no-extensions", "--no-mcp", "--help"])
    const capable = ["--tools", "--extension", "--no-extensions", "--no-approve", "--no-mcp", "--no-session"]
      .every(flag => help.includes(flag))
    const plan = JSON.parse(await execute("python3", [script, "--schedule", "--agent-workers", capable ? "2" : "1"]))
    if (plan.workers === 0) return "No eligible Spec Slices assignment. Check dependencies before proceeding."
    if (!capable || plan.model !== model || process.env.SPEC_SLICES_URL) return serial
    if (plan.mode !== "parallel" || plan.workers !== 2 || !independent(plan.assignments)) {
      return serial + " Capacity or independence not confirmed."
    }
    const root = realpathSync(mkdtempSync(join(tmpdir(), "spec-slices-")))
    for (const assignment of plan.assignments as Assignment[]) {
      const cwd = join(root, assignment.task)
      const branch = "spec-slices/" + root.split("/").at(-1) + "/" + assignment.task
      await git("worktree", "add", "-b", branch, cwd, base)
      workers.push({ ...assignment, cwd, branch, model, provider, url })
    }
    if (await git("rev-parse", "HEAD") !== base || await git("status", "--porcelain")) {
      throw Error("Baseline changed")
    }
  } catch {
    return [serial, "Parallel setup failed; inspect any prepared worktrees.", ...workers.map(w => w.cwd)].join(" ")
  }
  const results = await Promise.allSettled(workers.map(async worker => {
    const prompt = "Implement only " + worker.task + " of " + worker.story +
      " in the active Spec Kit feature. Read its source requirements first. " +
      "Apply the installed requirements policy below. Read the project's requirements.acceptance_automation setting, default required. Use only relevant guidance for this task.\n\n" +
      guidanceText + "\n\n" +
      "Use literal relative paths. Only write inside " + worker.paths.join(", ") +
      ". Leave changes for parent review and tests. Report blockers and proposed checks."
    await execute("env", ["SPEC_SLICES_WORKER=" + JSON.stringify(worker),
      "pi", "--print", "--offline", "--no-session", "--no-approve", "--no-extensions",
      "--no-mcp", "--no-skills", "--no-prompt-templates", "--extension", fileURLToPath(import.meta.url),
      "--tools", readTools.join(","), "--provider", provider, "--model", model, prompt], worker.cwd, 900000)
    return execute("git", ["status", "--porcelain", "--untracked-files=all"], worker.cwd)
  }))
  const reports = results.map((result, i) => {
    const worker = workers[i]
    const status = result.status === "rejected" ? "failed" :
      result.value ? result.value.split("\n").length + " pending paths" : "no changes"
    return [worker.story, worker.task, worker.branch, worker.cwd, status].join(" ")
  })
  return ["Spec Slices worker results. Inspect worktree diffs, including new files.",
    "Integrate only one story at a time, in queue order. Review and test each increment on the current baseline.",
    "After an authorized release, refresh the baseline and rerun regression tests before accepting the next story.",
    "Retry failed or empty work serially after reviewing any partial changes. No automatic commit or merge.",
    ...reports].join("\n")
}

export default function (pi: ExtensionAPI) {
  if (process.env.SPEC_SLICES_WORKER) {
    restrictWorker(pi, JSON.parse(process.env.SPEC_SLICES_WORKER))
    return
  }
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
    const compaction = pi.getSettings?.()?.compaction
    const reserve = compaction?.modelOverrides?.[model.provider + "/" + model.id]?.reserveTokens
      ?? compaction?.reserveTokens
    const used = ctx.getContextUsage?.()?.tokens
    process.env.SPEC_SLICES_PI = JSON.stringify({
      model: model.id, provider: model.provider, url,
      window: model.contextWindow, output: model.maxTokens,
      reserve: reserve != null && Number.isSafeInteger(reserve) && reserve >= 0 ? reserve : undefined,
      used: used != null && Number.isSafeInteger(used) && used >= 0 ? used : null,
    })
  }
  let running = false
  async function run(ctx: ExtensionContext) {
    if (running) return "Spec Slices workers already active. Wait for their results."
    running = true
    try {
      update(ctx)
      const result = await dispatch(pi, ctx)
      return result + "\nRespect project rules and preserve work in progress. " +
        "Apply the installed requirements policy at " + guidance + " by default, using only the relevant guidance for each active unit. " +
        "Verify evidence against the selected requirements and honor requirements.acceptance_automation (default required). " +
        "Deliver one usable increment at a time. Validate existing evidence before resuming. " +
        "Run focused checks and regression on the integrated candidate. " +
        "Never deploy without authorization. Report results, blockers and the next step. " +
        "Stop after the first increment or a blocker."
    } finally { running = false }
  }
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
        const argv = [script, "--budget"]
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
        const result = await pi.exec("python3", [script, "--verify-unit", id], {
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
  pi.registerCommand("slice-run", {
    description: "Schedule the current Spec Slices queue and delegate independent tasks when possible",
    async handler(args, ctx) {
      if (args.trim() || running || !ctx.isIdle()) {
        ctx.ui.notify("Run /slice-run without arguments while idle.", "warning")
        return
      }
      const report = await run(ctx)
      ctx.ui.notify(report, "info")
      if (!ctx.signal?.aborted) await pi.sendUserMessage("Implement only eligible Spec Slices queue work. " + report)
    },
  })
  pi.on("before_agent_start", (event, ctx) => {
    if (event.messageType !== "user" || !/\bspec[- ]slices\b/i.test(event.prompt)) return
    if (ctx?.isProjectTrusted?.() &&
        /^spec[- ]slices:\s*(implemente a fila|implement the queue)[.!]?$/i.test(event.prompt.trim())) {
      return run(ctx).then(report => ({ systemPrompt: event.systemPrompt + "\n" + report }))
    }
    return {
      systemPrompt: event.systemPrompt +
        "\nWhen asked to implement the Spec Slices queue, inspect the first open task with " +
        resume + ". " + conflict +
        "For a verified prior unit, add --after UNIT --evidence FILE using current project evidence. " +
        "Approved unit checks run automatically on that resume. If a check fails, inspect its result before continuing. " +
        "Work on one unit at a time and record its check, evidence and next ID. " +
        "For BDD, reuse acceptance/steps and validate .feature files with npm --prefix acceptance run check. " +
        "To initialize a new suite on request use node " + JSON.stringify(join(script, "../../bdd/init.mjs")) + ". " +
        "Honor explicit selectors and project validation rules. Apply the installed requirements policy at " + JSON.stringify(guidance) + " by default, reading only portions relevant to this unit. Keep functional and nonfunctional requirements observable, source-linked and verifiable. Apply readiness and completion to the selected unit. Automate acceptance by default and honor requirements.acceptance_automation. Resolve ambiguity from project sources, escalate indispensable decisions only and continue independent work. Preserve choice of valid tools and order. Use software for deterministic checks and the agent for semantic judgments. Claims are not evidence.",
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
  pi.on("session_compact", (_, ctx) => update(ctx))
  pi.on("model_select", (event, ctx) => update(ctx, event.model))
  pi.on("tool_call", (event, ctx) => { if (event.toolName === "bash") update(ctx) })
  pi.on("user_bash", (_, ctx) => update(ctx))
  pi.on("session_shutdown", () => { delete process.env.SPEC_SLICES_PI })
}
