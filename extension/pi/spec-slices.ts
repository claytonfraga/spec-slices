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
const continuation = "Follow prev:N and next:N with --page N in the same review or Prev and Next in numbered files. " +
  "Use the active model to check meaning and exceptions across each complete relevant element in source order. Preserve navigation during edits. "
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
  type ResumeInput = { after?: string, evidence?: string, feature?: string }
  type Recovery = {
    attempt: string, input: ResumeInput, session: string, startingCompaction: number,
    retryStarted: boolean, requested: boolean, notice: string,
  }
  let pending: Recovery | undefined
  const stopped = new Set<string>()
  let compaction = 0
  let reason = "unknown"
  function usage(ctx: ExtensionContext) {
    const measured = ctx.getContextUsage?.()?.tokens
    return typeof measured === "number" && Number.isSafeInteger(measured) && measured >= 0 ? measured : null
  }
  const session = (ctx: ExtensionContext) => {
    const id = ctx.sessionManager?.getSessionId()
    if (!id || !ctx.model || !ctx.isProjectTrusted?.()) return undefined
    return createHash("sha256").update(JSON.stringify(
      [realpathSync(ctx.cwd), id, ctx.model.provider, ctx.model.id, ctx.model.baseUrl])).digest("hex")
  }

  type QueueState = { status: "ready" | "complete" | "blocked", scope: string, open: number, next: string | null }
  type QueueCheckpoint = { task: string, after: string, evidence: string, next: string }
  type QueueRun = {
    session: string, state: QueueState, retried: boolean,
    proofs: Set<string>, settledProofCount: number, checkpoint?: QueueCheckpoint,
  }
  let queueRun: QueueRun | undefined
  let queueGeneration = 0
  const queuePrompt = "Spec Slices: continue until the queue is complete."
  const queueCommand = /^spec[- ]slices:\s*(?:continue until the queue is complete|continue até concluir a fila)[.!]?$/i

  function stopQueue() {
    queueRun = undefined
    queueGeneration++
  }

  async function queueState(ctx: ExtensionContext): Promise<QueueState> {
    const result = await pi.exec("python3", [script, "--queue-state"], {
      cwd: ctx.cwd, signal: ctx.signal, timeout: 15000, maxBuffer: 16384,
    })
    if (result.code !== 0 || result.killed || result.truncated)
      throw Error(result.stderr.trim().slice(0, 1200) || "Queue state unavailable.")
    const state = JSON.parse(result.stdout)
    if (typeof state.scope !== "string" || !Number.isSafeInteger(state.open) || state.open < 0 ||
        !(state.status === "ready" && state.open > 0 && typeof state.next === "string" ||
          state.status === "complete" && state.open === 0 && state.next === null ||
          state.status === "blocked" && state.open > 0 && state.next === null))
      throw Error("Invalid queue state.")
    return state
  }

  const queueGuidance = "Continue through eligible Spec Slices work until the queue is complete. " +
    "Use spec_slices_resume for the current unit and its evidence. Use the project checks and preserve existing evidence. " +
    "If a decision or permission is indispensable and no eligible work can proceed, call spec_slices_pause_queue with the reason. " +
    "Do not change publication permissions or mark work complete without the project's required evidence."

  async function startQueue(ctx: ExtensionContext, systemPrompt: string) {
    const id = session(ctx)
    if (!id) {
      ctx.ui.notify("Continuous Spec Slices work requires a trusted project and an active session.", "warning")
      return
    }
    const generation = queueGeneration
    try {
      const state = await queueState(ctx)
      if (generation !== queueGeneration || ctx.signal?.aborted || session(ctx) !== id) return
      if (state.status === "ready")
        queueRun = { session: id, state, retried: false, proofs: new Set(), settledProofCount: 0 }
      return { systemPrompt: systemPrompt + "\n" +
        (state.status === "ready" ? queueGuidance + " First eligible task: " + state.next :
          "Report this Spec Slices queue state without changing the project: " + state.status) }
    } catch (error) {
      ctx.ui.notify("Spec Slices queue was not started. " + String(error), "warning")
      return { systemPrompt: systemPrompt + "\nReport that the queue preflight failed and leave the project as is." }
    }
  }

  pi.registerCommand("slice-continue", {
    description: "Supervise the default Spec Slices queue until completion, pause, or a blocker",
    async handler(args, ctx) {
      if (args.trim() || !ctx.isIdle() || !session(ctx)) {
        ctx.ui.notify("Run /slice-continue without arguments in an idle, trusted project.", "warning")
        return
      }
      await pi.sendUserMessage(queuePrompt)
    },
  })
  pi.registerCommand("slice-stop", {
    description: "Cancel automatic Spec Slices queue continuation",
    async handler(_args, ctx) {
      stopQueue()
      clearRecovery()
      ctx.ui.notify("Spec Slices automatic continuation stopped.", "info")
    },
  })
  pi.registerTool?.({
    name: "spec_slices_pause_queue",
    label: "Pause Spec Slices queue",
    description: "Pause an authorized continuous queue when no eligible work can proceed without an indispensable decision or permission.",
    parameters: { type: "object", additionalProperties: false, required: ["reason"],
      properties: { reason: { type: "string", minLength: 1, maxLength: 600 } } } as unknown as
      Parameters<ExtensionAPI["registerTool"]>[0]["parameters"],
    executionMode: "sequential",
    async execute(_call, input: { reason: string }, _signal, _update, ctx) {
      if (!queueRun || queueRun.session !== session(ctx)) throw Error("No active continuous Spec Slices queue.")
      stopQueue()
      clearRecovery()
      return { content: [{ type: "text", text: "Spec Slices queue paused. " + input.reason }], details: {} }
    },
  })

  function noteVerifiedUnit(run: QueueRun | undefined, result: Awaited<ReturnType<typeof invokeResume>>,
                            ctx: ExtensionContext) {
    if (!run || queueRun !== run || ctx.signal?.aborted || session(ctx) !== run.session ||
        result.code !== 0 || !result.stderr.split("\n").some(line =>
          line.startsWith("Spec Slices | Verification passed | "))) return
    try {
      const packet = JSON.parse(result.stdout)
      if (!Array.isArray(packet.sources) || !packet.sources.length ||
          !packet.sources.every((path: string) => path === run.state.scope ||
            typeof path === "string" && dirname(path) === join(dirname(run.state.scope), "slices", "tasks")) ||
          !/^[ST][0-9][\w-]*$/.test(packet.task) || typeof packet.after !== "string" ||
          !packet.after.startsWith(packet.task + ".") || typeof packet.evidence !== "string") return
      if (run.proofs.has(packet.after)) return
      const next = packet.review_parent === true ? "check the parent task for closure" :
        typeof packet.unit === "string" && packet.unit.startsWith(packet.task + ".") ? packet.unit : undefined
      if (!next) return
      run.proofs.add(packet.after)
      run.checkpoint = { task: packet.task, after: packet.after, evidence: packet.evidence, next }
    } catch { /* Unstructured output is not verified progress. */ }
  }

  function clearRecovery() { pending = undefined }
  function contextNotice(ctx: ExtensionContext, status: string, recovery?: Recovery) {
    return JSON.stringify({
      status, attempt: recovery?.attempt,
      compaction_reason: recovery && recovery.startingCompaction !== compaction ? reason : "unknown",
      capabilities: { observe_usage: typeof ctx.getContextUsage === "function", observe_compaction: true,
        request_compaction: typeof ctx.compact === "function",
        replace_session: false },
    })
  }
  async function invokeResume(input: ResumeInput, ctx: ExtensionContext, id: string, signal?: AbortSignal, attempt?: string) {
    update(ctx)
    const argv = [script, "--quiet", "--task", "resume", "--context-session", id]
    if (input.after && input.evidence) argv.push("--after", input.after, "--evidence", input.evidence)
    if (input.feature) argv.push("--feature", input.feature)
    const measured = usage(ctx)
    if (measured !== null) argv.push("--used", String(measured))
    if (attempt) argv.push("--retry-context", attempt)
    const result = await pi.exec("python3", argv, {
      cwd: ctx.cwd, signal: signal ?? ctx.signal, timeout: 360000, maxBuffer: 65536,
    })
    if (result.killed || result.truncated) throw Error("Spec Slices resume stopped or output was truncated.")
    return result
  }
  function pressure(result: Awaited<ReturnType<typeof invokeResume>>) {
    if (result.code !== 75) return undefined
    const notice = result.stderr.trim().split("\n").at(-1)
    if (!notice) return undefined
    try {
      const state = JSON.parse(notice)
      if (state.status === "awaiting_context_recovery" && /^[a-f0-9]{64}$/.test(state.attempt))
        return { attempt: state.attempt as string, notice }
    } catch { /* An unstructured failure does not authorize recovery. */ }
  }
  async function retry(ctx: ExtensionContext, signal?: AbortSignal) {
    const recovery = pending
    const used = usage(ctx)
    if (!recovery || recovery.retryStarted || recovery.startingCompaction === compaction ||
        used === null || signal?.aborted || ctx.signal?.aborted || session(ctx) !== recovery.session) return
    recovery.retryStarted = true
    try {
      const run = queueRun
      const result = await invokeResume(recovery.input, ctx, recovery.session, signal, recovery.attempt)
      if (pending !== recovery || session(ctx) !== recovery.session || signal?.aborted || ctx.signal?.aborted) return
      if (result.code === 0) {
        noteVerifiedUnit(run, result, ctx)
        return contextNotice(ctx, "context_recovered", recovery) + "\n" + result.stdout.trim()
      }
      stopped.add(recovery.attempt)
      return contextNotice(ctx, "context_recovery_stopped", recovery) + "\n" + result.stderr.trim() +
        "\n" + result.stdout.trim() + "\nContinue independent work when available."
    } catch (error) {
      if (signal?.aborted || ctx.signal?.aborted) return
      stopped.add(recovery.attempt)
      return contextNotice(ctx, "context_recovery_stopped", recovery) + "\n" + String(error)
    } finally {
      if (pending === recovery) clearRecovery()
    }
  }

  // The actual schema is JSON Schema. Pi validates it before invoking the tool.
  const resumeParameters = {
    type: "object", additionalProperties: false,
    properties: {
      after: { type: "string", minLength: 1, maxLength: 80 },
      evidence: { type: "string", minLength: 1, maxLength: 1024 },
      feature: { type: "string", minLength: 1, maxLength: 256 },
    },
  }
  pi.registerTool?.({
    name: "spec_slices_resume",
    label: "Spec Slices resume",
    description: "Read the first Spec Slices unit or resume after a verified unit. Supply both after and evidence or neither. Use this tool instead of a shell pipeline for queue advances. A context-recovery response is handled by the host and never calls for a manual /compact.",
    parameters: resumeParameters as unknown as Parameters<ExtensionAPI["registerTool"]>[0]["parameters"],
    executionMode: "sequential",
    async execute(_call, input: ResumeInput, signal, _update, ctx) {
      const message = (text: string) => ({ content: [{ type: "text" as const, text }], details: {} })
      const id = session(ctx)
      if (!id) throw Error("Spec Slices resume requires a trusted project and an active session.")
      if (Boolean(input.after) !== Boolean(input.evidence))
        throw Error("Supply both after and project-relative evidence, or neither.")
      if (pending && pending.session !== id) clearRecovery()
      if (pending) {
        if (["after", "evidence", "feature"].some(key => input[key as keyof ResumeInput] !== pending!.input[key as keyof ResumeInput]))
          return message("A different Spec Slices resume is waiting for context recovery. Continue independent work until recovery completes.")
        return message(await retry(ctx, signal) ?? pending?.notice ?? "Spec Slices resume cancelled.")
      }
      const run = queueRun
      const result = await invokeResume(input, ctx, id, signal)
      if (result.code === 0) {
        if (!signal?.aborted) noteVerifiedUnit(run, result, ctx)
        return message(result.stdout.trim())
      }
      const event = pressure(result)
      if (!event) throw Error([result.stderr.trim(), result.stdout.trim()].filter(Boolean).join("\n"))
      if (stopped.has(event.attempt)) return message(contextNotice(ctx, "context_recovery_stopped") +
        "\nThis attempt already exhausted recovery. The work order is preserved. Continue independent work when available.")
      pending = {
        ...event, input: { ...input }, session: id, startingCompaction: compaction,
        retryStarted: false, requested: false,
        notice: event.notice + "\n" + contextNotice(ctx, "waiting_for_compaction") +
          "\nContext recovery is pending. The Pi adapter will check for a fresh measurement and resume automatically. Continue independent work when available.",
      }
      return message(pending.notice)
    },
  })

  pi.on("agent_before_settle", async (event, ctx) => {
    if (pending && event.context.canContinue) {
      const result = await retry(ctx)
      if (result) return {
        entries: [...event.entries, { type: "custom_message", customType: "spec-slices-recovery",
          content: result, display: true }],
        continue: Boolean(event.continue) || result.startsWith('{"status":"context_recovered"'),
      }
    }
    const run = queueRun
    if (!run || pending) return
    if (event.outcome !== "completed" || ctx.signal?.aborted || session(ctx) !== run.session) {
      stopQueue()
      return
    }
    if (event.continue || event.context.pendingMessages?.length) return
    try {
      const state = await queueState(ctx)
      if (queueRun !== run || ctx.signal?.aborted || session(ctx) !== run.session) return
      // An assistant stop leaves the original boundary without runnable context.
      // The appended custom message supplies that context for Pi to continue.
      const notice = (message: string, proceed = false) => ({
        entries: [...event.entries, { type: "custom_message" as const,
          customType: "spec-slices-queue", content: message, display: true }],
        continue: proceed,
      })
      if (state.scope !== run.state.scope || state.status !== "ready") {
        stopQueue()
        return notice(state.scope !== run.state.scope ? "Spec Slices queue paused because the feature changed." :
          "Spec Slices queue " + state.status + ".")
      }
      const checkpoint = run.checkpoint?.task === state.next ? run.checkpoint : undefined
      const progressed = state.open < run.state.open || Boolean(checkpoint && run.proofs.size > run.settledProofCount)
      if (!progressed && run.retried) {
        stopQueue()
        return notice("Spec Slices queue paused at " + state.next +
          " after a continuation without a task closure or a newly verified unit. Inspect the recorded evidence before resuming.")
      }
      run.state = state
      run.retried = !progressed
      run.settledProofCount = run.proofs.size
      const proof = checkpoint ? " A completed verification produced this checkpoint: " +
        JSON.stringify(checkpoint) + ". Continue from it if it still matches the current files and evidence." : ""
      return notice("Spec Slices queue has " + state.open + " open tasks. Next eligible task: " +
        state.next + "." + proof + " " + queueGuidance + " Start from current queue and evidence.", true)
    } catch (error) {
      if (queueRun === run) {
        stopQueue()
        ctx.ui.notify("Spec Slices queue paused. " + String(error), "warning")
      }
    }
  })
  pi.on("agent_settled", (event, ctx) => {
    if (event.aborted) stopQueue()
    const recovery = pending
    if (!recovery) return
    if (event.aborted || ctx.signal?.aborted || session(ctx) !== recovery.session) {
      clearRecovery()
      return
    }
    function report(text: string, triggerTurn = false) {
      if (pending !== recovery || session(ctx) !== recovery.session) return
      pi.sendMessage({ customType: "spec-slices-recovery", content: text, display: true }, { triggerTurn })
    }
    // Explicit compaction cancels an active run, so use it only at settlement.
    // An existing native compaction may have completed without a new usage
    // sample. Request one follow-up turn so its first tool call can remeasure.
    if (recovery.requested) {
      stopped.add(recovery.attempt)
      clearRecovery()
      pi.sendMessage({ customType: "spec-slices-recovery", display: true,
        content: contextNotice(ctx, "context_recovery_stopped", recovery) +
          "\nNo fresh context usage was observed. The work order is preserved. Continue independent work when available.",
      })
      return
    }
    recovery.requested = true
    const requestMeasurement = () => report(contextNotice(ctx, "awaiting_fresh_usage", recovery) +
      "\nCall spec_slices_resume again with the exact saved selectors: " + JSON.stringify(recovery.input) +
      ". Honor the returned next unit and continue the current work.", true)
    if (compaction !== recovery.startingCompaction) return requestMeasurement()
    if (typeof ctx.compact !== "function" || !ctx.isIdle()) {
      stopped.add(recovery.attempt)
      report(contextNotice(ctx, "context_recovery_unavailable", recovery) +
        "\nAutomatic compaction is unavailable. The work order is preserved. Continue independent work when available.")
      clearRecovery()
      return
    }
    ctx.compact({
      customInstructions: "Preserve the current Spec Slices task, exact evidence path and remaining work.",
      onComplete: requestMeasurement,
      onError: () => {
        if (pending !== recovery) return
        stopped.add(recovery.attempt)
        report(contextNotice(ctx, "context_recovery_failed", recovery) +
          "\nCompaction failed. The work order is preserved. Continue independent work when available.")
        if (pending === recovery) clearRecovery()
      },
    })
  })

  let running = false
  async function run(ctx: ExtensionContext) {
    if (running) return "Spec Slices workers already active. Wait for their results."
    running = true
    try {
      update(ctx)
      const result = await dispatch(pi, ctx)
      return result + "\nRespect project rules and preserve work in progress. " + continuation +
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
    if (event.messageType !== "user") return
    stopQueue()
    if (queueCommand.test(event.prompt.trim())) return startQueue(ctx, event.systemPrompt)
    if (!/\bspec[- ]slices\b/i.test(event.prompt)) return
    if (ctx?.isProjectTrusted?.() &&
        /^spec[- ]slices:\s*(implemente a fila|implement the queue)[.!]?$/i.test(event.prompt.trim())) {
      return run(ctx).then(report => ({ systemPrompt: event.systemPrompt + "\n" + report }))
    }
    return {
      systemPrompt: event.systemPrompt +
        "\nWhen asked to implement the Spec Slices queue, use spec_slices_resume for structured automatic context recovery. " +
        "If this tool is unavailable, run " + resume + ". " + conflict + continuation +
        "Supply after and evidence to the tool for a verified prior unit, or use the matching CLI flags if the tool is unavailable. " +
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
  pi.on("session_start", (_, ctx) => { stopQueue(); clearRecovery(); stopped.clear(); update(ctx) })
  pi.on("session_compact", (event, ctx) => {
    compaction++
    reason = event.reason ?? "unknown"
    update(ctx)
  })
  pi.on("session_tree", () => { stopQueue(); clearRecovery() })
  pi.on("model_select", (event, ctx) => { stopQueue(); clearRecovery(); update(ctx, event.model) })
  pi.on("tool_call", (event, ctx) => { if (event.toolName === "bash") update(ctx) })
  pi.on("user_bash", (_, ctx) => update(ctx))
  pi.on("session_shutdown", () => { stopQueue(); clearRecovery(); delete process.env.SPEC_SLICES_PI })
}
