import assert from "node:assert/strict"
import { createHash } from "node:crypto"
import test from "node:test"
import { mkdirSync, mkdtempSync, rmSync, symlinkSync } from "node:fs"
import { tmpdir } from "node:os"
import { dirname, join } from "node:path"
import install from "../pi/spec-slices.ts"

function adapter() {
  const hooks = {}
  install({ registerCommand(name, command) { hooks[name] = command.handler }, on(name, handler) { hooks[name] = handler } })
  return hooks
}

test("queue guidance preserves the project prompt and ignores unrelated prompts", () => {
  const start = adapter().before_agent_start
  const request = { systemPrompt: "Project constraints", messageType: "user", prompt: "Use Spec Slices" }
  const systemPrompt = start(request).systemPrompt
  assert.match(systemPrompt, /^Project constraints[\s\S]+--task resume/)
  assert.match(systemPrompt, /requirements policy at[\s\S]+guidance[\\/]requirements\.md/)
  assert.equal(start({ ...request, prompt: "Review my code" }), undefined)
  assert.equal(start({ messageType: "custom" }), undefined)
})

test("a third identical text read in a task run gets a nonblocking hint", () => {
  const hooks = adapter()
  const read = {
    toolName: "read", input: { path: "tasks.md" },
    content: [{ type: "text", text: "Original result" }], structuredContent: { ok: true },
  }
  const inspect = { toolName: "bash", input: { command: "python3 scripts/slices.py --task resume" } }
  const result = hooks.tool_result
  result({ ...inspect, isError: true })
  for (let i = 0; i < 3; i++) assert.equal(result(read), undefined)
  result(inspect)
  assert.equal(result(read), undefined)
  assert.equal(result({ ...read, input: { ...read.input, offset: 20 } }), undefined)
  assert.equal(result({ ...read, content: [{ type: "text", text: "Changed" }] }), undefined)
  assert.equal(result(read), undefined)
  const hint = result(read)
  assert.deepEqual(hint.content[0], read.content[0])
  assert.deepEqual(hint.structuredContent, read.structuredContent)
  assert.match(hint.content[1].text, /third identical read/)
  assert.equal(result(read), undefined)
  result({ toolName: "edit" })
  assert.equal(result(read), undefined)
  assert.equal(result(read), undefined)
  hooks.agent_start()
  assert.equal(result(read), undefined)
})

const model = { id: "local", provider: "fixture", baseUrl: "http://localhost:8080/v1" }
const plan = {
  mode: "parallel", workers: 2, model: model.id,
  assignments: [
    { story: "US1", task: "T055-A", paths: ["src/a/"] },
    { story: "US2", task: "T002", paths: ["src/b"] },
  ],
}

function isolateEnvironment(t) {
  for (const name of ["SPEC_SLICES_PI", "SPEC_SLICES_URL"]) {
    const saved = process.env[name]
    delete process.env[name]
    t.after(() => {
      if (saved === undefined) delete process.env[name]
      else process.env[name] = saved
    })
  }
}

function scheduler(t, options = {}) {
  const hooks = {}
  const runs = []
  const simulated = []
  const reservations = new Map()
  const released = []
  const claims = []
  const preview = options.plan ?? plan
  const queue = [...(preview.assignments ?? []), ...(options.extra ?? [])]
  const ctx = {
    cwd: process.cwd(), model: options.model ?? model, isIdle: () => true,
    isProjectTrusted: () => !options.untrusted,
    getContextUsage: () => ({ tokens: 10 }),
    ui: { notify(value) { report = value } },
  }
  isolateEnvironment(t)
  let report
  install({
    on(name, handler) { hooks[name] = handler },
    registerCommand(name, command) { hooks[name] = command.handler },
    async sendUserMessage(value) { report = value },
    async exec(command, args, { cwd }) {
      let stdout = ""
      let code = 0
      if (command === "pi") stdout = "--tools --extension --no-extensions --no-approve --no-mcp --no-session"
      if (command === "python3") {
        if (args[1] === "--release-worker") {
          released.push(args[2])
          reservations.delete(args[2])
          stdout = "{}"
        } else {
          assert.deepEqual(args.slice(1, 3), ["--pull", "--isolated-runtime"])
          if (!args.includes("--worker-id")) stdout = JSON.stringify(args.length === 3 ? preview :
            { ...preview, workers: queue.length, assignments: queue })
          else {
            assert.equal(args[3], "--worker-id")
            const id = args[4]
            const assignment = options.shrinkAt === claims.length ? undefined : queue.shift()
            claims.push(args)
            if (assignment) reservations.set(id, assignment.task)
            stdout = JSON.stringify(assignment ? { workers: 1, assignments: [assignment],
              reservation: { worker: id, expires: Math.floor(Date.now() / 1000) + 1800 }, model: preview.model } : { workers: 0 })
          }
        }
      }
      if (command === "git" && args.includes("HEAD")) stdout = "base"
      if (command === "git" && args[0] === "status" &&
          (options.dirty || (cwd !== ctx.cwd && !cwd.endsWith("/" + options.empty)))) stdout = " M file"
      if (command === "git" && args[0] === "worktree") {
        const path = args.at(-2)
        if (!simulated.length) t.after(() => rmSync(dirname(path), { recursive: true, force: true }))
        simulated.push(path)
        if (options.failSetup) code = 1
      }
      if (command === "env") {
        assert.ok(simulated.includes(cwd))
        runs.push({ args, cwd })
        await new Promise(resolve => setImmediate(resolve))
        assert.ok(reservations.size > 0)
        if (options.worker) await options.worker(cwd)
        if (options.failWorker) code = 1
      }
      return { stdout, code }
    },
  })
  return { hooks, runs, ctx, simulated, reservations, released, claims, report: () => report }
}

test("explicit queue dispatch starts bounded workers and reports editable worktrees", async t => {
  const s = scheduler(t)
  await s.hooks["slice-run"]("", s.ctx)
  assert.equal(s.runs.length, 2)
  assert.notEqual(s.runs[0].cwd, s.runs[1].cwd)
  for (const { args, cwd } of s.runs) {
    assert.ok(args.includes("--no-mcp") && args.includes("--no-extensions"))
    assert.match(args.at(-1), /Apply the installed requirements policy below/)
    assert.match(args.at(-1), /Definition of Ready/)
    assert.match(args.at(-1), /PENDING_THRESHOLD/)
    assert.equal(args[args.indexOf("--model") + 1], model.id)
    assert.equal(args[args.indexOf("--provider") + 1], model.provider)
    assert.ok(s.report().includes(cwd))
  }
})

test("dirty, untrusted, incompatible or incomplete starts cannot bypass admission", async t => {
  const overlap = { ...plan, assignments: [plan.assignments[0], { story: "US2", task: "T002", paths: ["src"] }] }
  for (const options of [{ dirty: true }, { untrusted: true }, { failSetup: true },
      { plan: { workers: 0, reasons: ["no capacity"] } }, { plan: overlap }, { plan: { ...plan, model: "other" } }, { plan: { mode: "serial", workers: 1 } }]) {
    const s = scheduler(t, options)
    await s.hooks["slice-run"]("", s.ctx)
    assert.equal(s.runs.length, 0)
    assert.match(s.report(), /No Spec Slices worker started/)
    assert.equal(s.reservations.size, 0)
  }
})

test("four isolated workers can include siblings on the selected remote model", async t => {
  const batch = { ...plan, workers: 4, assignments: [
    ...plan.assignments, { story: "US1", task: "T102", paths: ["src/c"] },
    { story: "US3", task: "S103", paths: ["src/d"] },
  ] }
  const s = scheduler(t, { plan: batch, model: { ...model, baseUrl: "https://example.org" } })
  await s.hooks["slice-run"]("", s.ctx)
  assert.equal(s.runs.length, 4)
  assert.ok(s.runs.every(({ args }) => !args[0].includes("example.org")))
  assert.deepEqual([...s.reservations.values()], batch.assignments.map(item => item.task))
  assert.match(s.report(), /reserved --worker-id pi-/)
})

test("rechecking a changed capacity skips new starts without stopping active work", async t => {
  const s = scheduler(t, { shrinkAt: 1 })
  await s.hooks["slice-run"]("", s.ctx)
  assert.equal(s.runs.length, 1)
  assert.deepEqual([...s.reservations.values()], ["T055-A"])
  assert.match(s.report(), /admission changed/)
  assert.match(s.report(), /expires.*Unix time/)
})

test("a freed slot pulls another task before the slower worker finishes", { timeout: 2000 }, async t => {
  let wake
  const waiting = new Promise(resolve => { wake = resolve })
  const s = scheduler(t, {
    empty: "T055-A", extra: [{ story: "US1", task: "T102", paths: ["src/c"] }],
    worker: async cwd => {
      if (cwd.endsWith("/T002")) await waiting
      if (cwd.endsWith("/T102")) wake()
    },
  })
  await s.hooks["slice-run"]("", s.ctx)
  assert.equal(s.runs.length, 3)
  assert.equal(s.released.length, 1)
  assert.deepEqual([...s.reservations.values()], ["T002", "T102"])
  assert.ok(s.claims[2].includes("T055-A") && s.claims[2].includes("--exclude-task"))
})

test("only explicit trusted queue prompts dispatch and worker failures are reported", async t => {
  const s = scheduler(t, { failWorker: true })
  const start = prompt => s.hooks.before_agent_start({ messageType: "user", prompt, systemPrompt: "" }, s.ctx)
  await start("Spec Slices: implemente a fila sem fazer alterações.")
  await start("Review the Spec Slices queue")
  assert.equal(s.runs.length, 0)
  const result = await start("Spec Slices: implemente a fila")
  assert.equal(s.runs.length, 2)
  assert.match(result.systemPrompt, /requirements policy at[\s\S]+guidance[\\/]requirements\.md/)
  assert.match(result.systemPrompt, /failed/)
  assert.match(result.systemPrompt, /Serialize conflicting or exclusive integrations/)
  assert.match(result.systemPrompt, /rerun regression tests/)
})

test("worker guards the model, worktree, lexical path, symlinks, shell and recursion", t => {
  const cwd = mkdtempSync(join(tmpdir(), "pi-worker-test-"))
  t.after(() => rmSync(cwd, { recursive: true, force: true }))
  mkdirSync(join(cwd, "src"))
  symlinkSync(tmpdir(), join(cwd, "src", "outside"))
  process.env.SPEC_SLICES_WORKER = JSON.stringify({ cwd, provider: model.provider,
    model: model.id, endpoint: createHash("sha256").update(model.baseUrl).digest("hex"),
    expires: Math.floor(Date.now() / 1000) + 1800, paths: ["src"] })
  const hooks = adapter()
  delete process.env.SPEC_SLICES_WORKER
  assert.equal(hooks["slice-run"], undefined)
  const check = (toolName, path, current = model) =>
    hooks.tool_call({ toolName, input: { path } }, { cwd, model: current })
  assert.equal(check("write", "src/ok.ts"), undefined)
  for (const path of ["src/../oops", "src/outside/escape", "src/.git/a", "src2/x", "/tmp/x", "~/a"]) {
    assert.ok(check("write", path).block)
  }
  assert.ok(check("bash", "src/x").block)
  assert.ok(check("edit", "src/x", { ...model, id: "other" }).block)
  assert.ok(check("edit", "src/x", { ...model, baseUrl: "https://other.example.org" }).block)
})


test("manual unit verification runs the offline CLI only in a trusted idle project", async () => {
  const hooks = {}
  const calls = []
  const notices = []
  install({
    registerCommand(name, command) { hooks[name] = command.handler },
    on() {},
    async exec(...args) {
      calls.push(args)
      return { code: 1, stdout: '{"unit":"T003.1","status":"failed"}', stderr: "" }
    },
  })
  const ctx = {
    isProjectTrusted: () => true, isIdle: () => true, cwd: process.cwd(),
    ui: { notify(...args) { notices.push(args) } },
  }
  await hooks["slice-verify"]("T003.1", { ...ctx, isProjectTrusted: () => false })
  await hooks["slice-verify"]("T003.1 --bad", ctx)
  assert.equal(calls.length, 0)
  await hooks["slice-verify"]("T003.1", ctx)
  assert.equal(calls[0][0], "python3")
  assert.deepEqual(calls[0][1].slice(1), ["--verify-unit", "T003.1"])
  assert.match(notices.at(-1)[0], /"status":"failed"/)
  assert.equal(notices.at(-1)[1], "warning")
})

test("budget refreshes Pi usage, model and reserve and only explains on request", async t => {
  isolateEnvironment(t)
  const hooks = {}
  const calls = []
  const notices = []
  const budget = {
    server_slot_ctx: 32768, client_ctx: 65536, effective_ctx: 32768, used_tokens: null,
    reserve_budget: 8192, slice_budget: 1024, mode: "adaptive", available_ctx: null,
    limiting_factor: "percent", harness_reserve: 8192,
  }
  install({
    on(name, handler) { hooks[name] = handler },
    registerCommand(name, command) { hooks[name] = command.handler },
    getSettings: () => ({ compaction: {
      reserveTokens: 8192, modelOverrides: { "fixture/other": { reserveTokens: 12288 } },
    } }),
    async exec(command, args, options) {
      const info = JSON.parse(process.env.SPEC_SLICES_PI)
      calls.push({ command, args, options, info })
      return { code: 0, stdout: JSON.stringify({ ...budget, used_tokens: info.used,
        explanation: args.includes("--explain") ? { policy: { mode: "adaptive" }, strict_gap_tokens: 1 } : undefined }) }
    },
  })
  const ctx = {
    model: { ...model, contextWindow: 65536, maxTokens: 4096 },
    isProjectTrusted: () => true, cwd: process.cwd(),
    ui: { notify(...args) { notices.push(args) } },
  }
  const run = hooks["slice-budget"]
  await run("", { ...ctx, isProjectTrusted: () => false })
  await run("explain --other", ctx)
  assert.equal(calls.length, 0)
  hooks.session_start({}, ctx)
  ctx.getContextUsage = () => ({ tokens: 0 })
  await run("", ctx)
  assert.equal(calls[0].command, "python3")
  assert.deepEqual(calls[0].args.slice(1), ["--budget"])
  assert.equal(calls[0].options.cwd, ctx.cwd)
  assert.equal(calls[0].info.used, 0)
  assert.equal(calls[0].info.reserve, 8192)
  assert.equal(notices.at(-1)[1], "info")
  assert.match(notices.at(-1)[0], /1024/)
  assert.doesNotMatch(notices.at(-1)[0], /strict_gap_tokens/)
  ctx.getContextUsage = () => ({ tokens: null })
  hooks.session_compact({}, ctx)
  assert.equal(JSON.parse(process.env.SPEC_SLICES_PI).used, null)
  await run("explain", ctx)
  assert.deepEqual(calls[1].args.slice(1), ["--budget", "--explain"])
  assert.equal(calls[1].info.used, null)
  assert.match(notices.at(-1)[0], /unknown/i)
  assert.match(notices.at(-1)[0], /strict_gap_tokens/)
  ctx.model = { ...ctx.model, id: "other" }
  ctx.getContextUsage = () => ({ tokens: 42 })
  hooks.model_select({ model: ctx.model }, ctx)
  await run("", ctx)
  assert.equal(calls[2].info.model, "other")
  assert.equal(calls[2].info.reserve, 12288)
  assert.equal(calls[2].info.used, 42)
})

test("budget warns on CLI failures and ignores incomplete output", async t => {
  isolateEnvironment(t)
  const notices = []
  const ctx = {
    model, isProjectTrusted: () => true, cwd: process.cwd(),
    ui: { notify(...args) { notices.push(args) } },
  }
  let run
  for (const result of [{ code: 1 }, { code: 0, stdout: "{" }, { code: 0, truncated: true, stdout: "{}" }]) {
    install({
      on() {},
      registerCommand(name, command) { if (name === "slice-budget") run = command.handler },
      async exec() { return result },
    })
    await run("", ctx)
    assert.equal(notices.at(-1)[1], "warning")
  }
  assert.equal(JSON.parse(process.env.SPEC_SLICES_PI).used, null)
})

function recoveryHost(t, settings = {}) {
  isolateEnvironment(t)
  let tool
  const hooks = {}, calls = [], messages = [], attempt = "a".repeat(64)
  const ctx = {
    cwd: process.cwd(), model: { ...model, contextWindow: 65536, maxTokens: 8192 },
    isIdle: () => true, isProjectTrusted: () => true,
    getContextUsage: () => ({ tokens: ctx.used }),
    sessionManager: { getSessionId: () => ctx.session },
    session: "s1", used: 49227,
  }
  if (settings.manual !== false) ctx.compact = cb => { ctx.compactRequest = cb }
  install({
    on(name, cb) { hooks[name] = cb },
    registerCommand() {},
    registerTool(definition) { tool = definition },
    sendMessage(message, options) { messages.push({ message, options }) },
    async exec(command, args) {
      calls.push({ command, args })
      if (args.includes("--retry-context") && ctx.used !== 49227) {
        assert.ok(ctx.used !== null)
        return { code: 0, stderr: "", stdout: '{"unit":"T201.5"}' }
      }
      if (settings.terminalError) return { code: 1, stderr: "Invalid evidence", stdout: "" }
      return { code: 75, stderr: JSON.stringify({ status: "awaiting_context_recovery", attempt }), stdout: "" }
    },
  })
  const input = { after: "T201.4", evidence: "evidence.md" }
  const call = (params = input) => tool.execute("tool-1", params, undefined, undefined, ctx)
  const compacted = (why = "threshold") => hooks.session_compact({ reason: why }, ctx)
  const beforeSettle = () => hooks.agent_before_settle({ context: { canContinue: true }, entries: [] }, ctx)
  const settle = (aborted = false) => hooks.agent_settled({ aborted }, ctx)
  return { ctx, calls, messages, attempt, tool, call, compacted, beforeSettle, settle }
}

test("Pi resumes T201.4 after native compaction and sends T201.5 to the model", async t => {
  const host = recoveryHost(t)
  const blocked = await host.call()
  assert.match(blocked.content[0].text, /awaiting_context_recovery/)
  assert.equal(host.calls.length, 1)
  host.ctx.used = null
  host.compacted()
  assert.equal(await host.beforeSettle(), undefined)
  assert.equal(host.calls.length, 1)
  host.ctx.used = 8192
  const continued = await host.beforeSettle()
  assert.ok(continued.continue)
  assert.match(continued.entries[0].content, /context_recovered.*threshold/)
  assert.match(continued.entries[0].content, /T201.5/)
  assert.equal(host.calls.length, 2)
  assert.equal(host.calls[1].command, "python3")
  const retry = host.calls[1].args
  assert.deepEqual(retry.slice(retry.indexOf("--after"), retry.indexOf("--after") + 4),
    ["--after", "T201.4", "--evidence", "evidence.md"])
  assert.deepEqual(retry.slice(-2), ["--retry-context", host.attempt])
  assert.equal(await host.beforeSettle(), undefined)
  assert.equal(host.calls.length, 2)
})

test("Pi requests unavailable native compaction at settlement only, then measures again", async t => {
  const host = recoveryHost(t)
  await host.call()
  assert.equal(host.ctx.compactRequest, undefined)
  host.settle()
  assert.ok(host.ctx.compactRequest)
  const options = host.ctx.compactRequest
  host.ctx.used = null
  host.compacted("manual")
  options.onComplete()
  assert.equal(host.calls.length, 1)
  assert.ok(host.messages[0].options.triggerTurn)
  assert.match(host.messages[0].message.content, /awaiting_fresh_usage.*manual/)
  host.ctx.used = 18972
  const completed = await host.call()
  assert.match(completed.content[0].text, /context_recovered.*manual/)
  assert.match(completed.content[0].text, /T201.5/)
})

test("Pi does not resume an aborted or replaced session", async t => {
  for (const type of ["abort", "replacement"]) {
    const host = recoveryHost(t)
    await host.call()
    if (type === "replacement") host.ctx.session = "s2"
    host.settle(type === "abort")
    assert.equal(host.ctx.compactRequest, undefined)
    assert.equal(host.calls.length, 1)
  }
})

test("Pi bounds insufficient recovery and exposes unsupported compaction and terminal errors", async t => {
  const host = recoveryHost(t)
  await host.call()
  host.compacted()
  const stopped = await host.beforeSettle()
  assert.equal(stopped.continue, false)
  assert.match(stopped.entries[0].content, /context_recovery_stopped/)
  await host.call()
  host.settle()
  assert.equal(host.ctx.compactRequest, undefined)
  const noAPI = recoveryHost(t, { manual: false })
  await noAPI.call()
  noAPI.settle()
  assert.match(noAPI.messages[0].message.content, /context_recovery_unavailable/)
  const failure = recoveryHost(t, { terminalError: true })
  await assert.rejects(failure.call(), /Invalid evidence/)
  failure.settle()
  assert.equal(failure.ctx.compactRequest, undefined)
})

function queueHost(t) {
  const hooks = {}, calls = [], warnings = [], prompts = []
  let id = "session"
  const cwd = mkdtempSync(join(tmpdir(), "slice-queue-test-"))
  t.after(() => rmSync(cwd, { recursive: true, force: true }))
  const ctx = { cwd, model, isIdle: () => true, isProjectTrusted: () => true,
    sessionManager: { getSessionId: () => id }, ui: { notify: text => warnings.push(text) } }
  const host = {
    state: { status: "ready", scope: "specs/001/tasks.md", next: "T301", open: 2 },
    replace: () => { id = "other" }, calls, warnings, prompts, ctx, hooks,
    start: (prompt = "Spec Slices: continue até concluir a fila.") =>
      hooks.before_agent_start({ messageType: "user", systemPrompt: "Constraints", prompt }, ctx),
    settle: (overrides = {}) => hooks.agent_before_settle({
      outcome: "completed", context: { canContinue: true }, entries: [], ...overrides,
    }, ctx),
  }
  install({
    on(name, handler) { hooks[name] = handler },
    registerCommand(name, command) { hooks[name] = command.handler },
    registerTool(tool) { hooks[tool.name] = tool.execute },
    async sendUserMessage(prompt) { prompts.push(prompt) },
    async exec(command, args) {
      if (args.includes("--task")) { host.resumeArgs = args; return host.resumeResult }
      if (host.barrier) await host.barrier
      calls.push([command, args.at(-1)])
      return host.error ? { code: 1, stdout: "", stderr: host.error } :
        { code: 0, stdout: JSON.stringify(host.state), stderr: "" }
    },
  })
  return host
}

test("continuous Pi queue advances across a normal stop and stops when complete", async t => {
  const host = queueHost(t)
  await host.hooks["slice-continue"]("", host.ctx)
  assert.deepEqual(host.prompts, ["Spec Slices: continue until the queue is complete."])
  assert.match((await host.start()).systemPrompt, /First eligible task: T301/)
  host.state = { ...host.state, next: "T302", open: 1 }
  const next = await host.settle()
  assert.equal(next.continue, true)
  assert.match(next.entries.at(-1).content, /Next eligible task: T302/)
  host.state = { ...host.state, status: "complete", next: null, open: 0 }
  const complete = await host.settle()
  assert.equal(complete.continue, false)
  assert.match(complete.entries.at(-1).content, /queue complete/)
  assert.equal(await host.settle(), undefined)
  assert.deepEqual(host.calls, Array.from({ length: 3 }, () => ["python3", "--queue-state"]))
})

test("continuous Pi queue retries no-progress once and pauses with the next task", async t => {
  const host = queueHost(t)
  await host.start()
  assert.equal((await host.settle()).continue, true)
  const result = await host.settle()
  assert.equal(result.continue, false)
  assert.match(result.entries.at(-1).content, /paused at T301/)
  assert.equal(await host.settle(), undefined)
})

test("continuous Pi queue honors cancel, project changes, user prompts and indispensable decisions", async t => {
  for (const action of ["stop", "abort", "error", "switch", "scope", "prompt", "pause", "blocked", "invalid"]) {
    const host = queueHost(t)
    await host.start()
    if (action === "stop") await host.hooks["slice-stop"]("", host.ctx)
    if (action === "abort" || action === "error") await host.settle({ outcome: action === "abort" ? "aborted" : "error" })
    if (action === "switch") host.replace()
    if (action === "scope") host.state.scope = "specs/002/tasks.md"
    if (action === "blocked") host.state = { ...host.state, status: "blocked", next: null }
    if (action === "invalid") host.error = "Dependency cycle"
    if (action === "prompt") await host.start("Review the tests")
    if (action === "pause")
      await host.hooks.spec_slices_pause_queue("call", { reason: "Requires approval" }, undefined, undefined, host.ctx)
    assert.notEqual((await host.settle())?.continue, true, action)
    assert.equal(await host.settle(), undefined, action)
  }
})

test("a newly verified unit continues the same task but replayed or foreign proof cannot keep it running", async t => {
  const host = queueHost(t)
  await host.start()
  const verify = async (after, next, source = host.state.scope, verified = true) => {
    host.resumeResult = { code: 0,
      stdout: JSON.stringify({ task: "T301", sources: [source], after, unit: next, evidence: "proof.md" }),
      stderr: verified ? "Spec Slices | Verification passed | check.log\n" : "" }
    await host.hooks.spec_slices_resume("call", { after, evidence: "proof.md" }, undefined, undefined, host.ctx)
  }
  assert.equal((await host.settle()).continue, true)
  await verify("T301.1", "T301.2")
  const result = await host.settle()
  assert.equal(result.continue, true)
  assert.match(result.entries.at(-1).content, /"after":"T301.1".*"next":"T301.2"/)
  await verify("T301.2", "T301.3", "specs/001/slices/tasks/001.md")
  assert.equal((await host.settle()).continue, true)
  await verify("T301.3", "T301.4", "specs/002/tasks.md")
  await verify("T301.3", "T301.4", host.state.scope, false)
  assert.equal((await host.settle()).continue, true)
  await verify("T301.2", "T301.3")
  assert.equal((await host.settle()).continue, false)
})

test("stopping during queue inspection prevents a stale continuation", async t => {
  const host = queueHost(t)
  await host.start()
  let release
  host.barrier = new Promise(resolve => { release = resolve })
  const settling = host.settle()
  await host.hooks["slice-stop"]("", host.ctx)
  release()
  assert.equal(await settling, undefined)
  assert.equal(await host.settle(), undefined)
})

test("no automatic continuation is armed for ordinary requests, pending user input, or a finished queue", async t => {
  const host = queueHost(t)
  await host.start("Use Spec Slices to describe T301.")
  assert.equal(await host.settle(), undefined)
  assert.equal(host.calls.length, 0)
  await host.start()
  assert.equal(await host.settle({ continue: true }), undefined)
  assert.equal(await host.settle({ context: { pendingMessages: [{ role: "user" }] } }), undefined)
  assert.equal(host.calls.length, 1)
  host.state = { ...host.state, status: "complete", next: null, open: 0 }
  assert.match((await host.start()).systemPrompt, /queue state.*complete/)
  assert.equal(await host.settle(), undefined)
})

test("assisted queues present allowed alternatives and preserve the reservation on resume", async t => {
  const host = queueHost(t)
  host.state.selection = "assisted"
  const hint = (await host.start()).systemPrompt
  assert.match(hint, /--candidates/)
  assert.match(hint, /--queue-version/)
  assert.doesNotMatch(hint, /First eligible task:/)
  host.resumeResult = {code: 0, stderr: "", stdout: '{"task":"T302"}'}
  await host.hooks.spec_slices_resume("call", {worker_id:"owned"}, undefined, undefined, host.ctx)
  assert.deepEqual(host.resumeArgs.slice(-2), ["--worker-id","owned"])
  host.state.next = "T303"
  const next = (await host.settle()).entries.at(-1).content
  assert.match(next, /--candidates/)
  assert.doesNotMatch(next, /Next eligible task:/)
  await assert.rejects(host.hooks.spec_slices_resume("call", {worker_id:"--bogus=value"},
    undefined, undefined, host.ctx), /worker/)
})

test("native selection uses current measurements and isolates each session's reservation", async t => {
  isolateEnvironment(t)
  let select, id = "private-session", used = 100
  const calls = []
  const ctx = { cwd: process.cwd(), model: { ...model, contextWindow: 98304, maxTokens: 8192 },
    getContextUsage: () => ({ tokens: used }), sessionManager: { getSessionId: () => id },
    isProjectTrusted: () => true }
  install({
    on() {}, registerCommand() {},
    registerTool(tool) { if (tool.name === "spec_slices_select") select = tool.execute },
    async exec(command, args) {
      assert.equal(command, "python3")
      calls.push(args.slice(1))
      assert.equal(JSON.parse(process.env.SPEC_SLICES_PI).used, used)
      return { code: 0, stdout: '{"selected":["T001"],"hardware":{"cpu":4},"telemetry":{"occupied_workers":2}}' }
    },
  })
  const run = input => select("call", input, undefined, undefined, ctx)
  await assert.rejects(run({ operation: "claim", task: "T001" }), /queue_version/)
  await assert.rejects(run({ operation: "release", reason: "unused" }), /explicit claim/)
  assert.equal(calls.length, 0)
  const result = await run({ operation: "claim" })
  const packet = JSON.parse(result.content[0].text)
  assert.equal(packet.claimed, false)
  assert.deepEqual(packet.selected, [])
  assert.equal(packet.reservation, undefined)
  assert.ok(!("hardware" in packet || "telemetry" in packet))
  const worker = calls[0].at(-1)
  assert.match(worker, /^pi-[a-f0-9]+$/)
  assert.deepEqual(calls[0], ["--quiet", "--current-session", "--pull", "--worker-id", worker])
  used = 1200
  await run({ operation: "release" })
  assert.deepEqual(calls[1], ["--quiet", "--release-worker", worker])
  id = "other-session"
  await run({ operation: "release" })
  assert.notEqual(calls[2].at(-1), worker)
  ctx.isProjectTrusted = () => false
  await assert.rejects(run({ operation: "claim" }), /trusted project/)
  assert.equal(calls.length, 3)
})

test("assisted selection pages eligible details while retaining every eligible ID", async t => {
  isolateEnvironment(t)
  const host = queueHost(t)
  const eligible = Array.from({ length: 11 }, (_, i) => "T" + (i + 1))
  const candidates = Array.from({ length: 158 }, (_, i) => ({
    task: "T" + (i + 1), title: "Task " + i, eligible: i < 11, reason: "x".repeat(1200),
    dependents: eligible,
  }))
  Object.assign(host.state, { eligible, candidates, completed: ["T000"], waiting: { T014: "private" },
    origins: { T014: "private" }, reasons: ["private"], queue_version: "a".repeat(64) })
  const select = async offset => {
    const result = await host.hooks.spec_slices_select("call", { operation: "candidates", offset },
      undefined, undefined, host.ctx)
    const text = result.content[0].text
    assert.ok(text.length < 6000)
    assert.doesNotMatch(text, /private|T000/)
    return JSON.parse(text)
  }
  const first = await select(0)
  assert.deepEqual(first.eligible, eligible)
  assert.equal(first.blocked_count, 147)
  assert.equal(first.blocked_sample.length, 2)
  assert.match(first.details_command, /--candidates/)
  assert.equal(first.next_offset, 8)
  const second = await select(first.next_offset)
  assert.equal(second.offset, 8)
  assert.equal(second.next_offset, null)
  assert.deepEqual([...first.candidates, ...second.candidates].map(c => c.task), eligible)
  assert.equal(second.queue_version, first.queue_version)
  await assert.rejects(select(-1), /offset/)
})
