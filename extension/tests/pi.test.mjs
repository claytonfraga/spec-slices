import assert from "node:assert/strict"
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
  assert.match(start(request).systemPrompt, /^Project constraints[\s\S]+--task resume/)
  assert.match(start(request).systemPrompt, /# Unit work-order policy[\s\S]+Definition of Done/)
  assert.match(start(request).systemPrompt, /independent of\s+the model and harness/)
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

function scheduler(t, options = {}) {
  const hooks = {}
  const runs = []
  const simulated = []
  const ctx = {
    cwd: process.cwd(), model, isIdle: () => true,
    isProjectTrusted: () => !options.untrusted,
    getContextUsage: () => ({ tokens: 10 }),
    ui: { notify() {} },
  }
  for (const name of ["SPEC_SLICES_CONTEXT", "SPEC_SLICES_URL"]) {
    const saved = process.env[name]
    delete process.env[name]
    t.after(() => {
      if (saved === undefined) delete process.env[name]
      else process.env[name] = saved
    })
  }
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
        assert.deepEqual(args.slice(1), ["--schedule", "--agent-workers", "2"])
        stdout = JSON.stringify(options.plan ?? plan)
      }
      if (command === "git" && args.includes("HEAD")) stdout = "base"
      if (command === "git" && args[0] === "status" && options.dirty) stdout = " M file"
      if (command === "git" && args[0] === "worktree") {
        const path = args.at(-2)
        if (!simulated.length) t.after(() => rmSync(dirname(path), { recursive: true, force: true }))
        simulated.push(path)
        if (options.failSetup) code = 1
      }
      if (command === "env") {
        assert.equal(simulated.length, 2)
        runs.push({ args, cwd })
        await new Promise(resolve => setImmediate(resolve))
        assert.equal(runs.length, 2)
        if (options.failWorker) code = 1
      }
      return { stdout, code }
    },
  })
  return { hooks, runs, ctx, simulated, report: () => report }
}

test("explicit queue dispatch starts bounded workers and reports editable worktrees", async t => {
  const s = scheduler(t)
  await s.hooks["slice-run"]("", s.ctx)
  assert.equal(s.runs.length, 2)
  assert.notEqual(s.runs[0].cwd, s.runs[1].cwd)
  for (const { args, cwd } of s.runs) {
    assert.ok(args.includes("--no-mcp") && args.includes("--no-extensions"))
    assert.equal(args[args.indexOf("--model") + 1], model.id)
    assert.equal(args[args.indexOf("--provider") + 1], model.provider)
    assert.match(args.at(-1), /# Unit work-order policy[\s\S]+PENDING_THRESHOLD/)
    assert.match(args.at(-1), /does not need access to an external path/)
    assert.ok(s.report().includes(cwd))
  }
})

test("serial fallback for dirty, untrusted, incompatible or incomplete starts", async t => {
  const overlap = { ...plan, assignments: [plan.assignments[0], { story: "US2", task: "T002", paths: ["src"] }] }
  for (const options of [{ dirty: true }, { untrusted: true }, { failSetup: true },
      { plan: overlap }, { plan: { ...plan, model: "other" } }, { plan: { mode: "serial", workers: 1 } }]) {
    const s = scheduler(t, options)
    await s.hooks["slice-run"]("", s.ctx)
    assert.equal(s.runs.length, 0)
    assert.match(s.report(), /one agent/)
  }
})

test("only explicit trusted queue prompts dispatch and worker failures are reported", async t => {
  const s = scheduler(t, { failWorker: true })
  const start = prompt => s.hooks.before_agent_start({ messageType: "user", prompt, systemPrompt: "" }, s.ctx)
  await start("Spec Slices: implemente a fila sem fazer alterações.")
  await start("Review the Spec Slices queue")
  assert.equal(s.runs.length, 0)
  const result = await start("Spec Slices: implemente a fila")
  assert.equal(s.runs.length, 2)
  assert.match(result.systemPrompt, /failed/)
  assert.match(result.systemPrompt, /only one story at a time/)
  assert.match(result.systemPrompt, /rerun regression tests/)
})

test("worker guards the model, worktree, lexical path, symlinks, shell and recursion", t => {
  const cwd = mkdtempSync(join(tmpdir(), "pi-worker-test-"))
  t.after(() => rmSync(cwd, { recursive: true, force: true }))
  mkdirSync(join(cwd, "src"))
  symlinkSync(tmpdir(), join(cwd, "src", "outside"))
  process.env.SPEC_SLICES_WORKER = JSON.stringify({ cwd, provider: model.provider,
    model: model.id, url: model.baseUrl, paths: ["src"] })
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
})

const first = { packet: { task: "T003", unit: "T003.1", check: "Confirm compilation" } }
const second = { packet: { task: "T003", unit: "T003.2" } }
const result = (text, isError = false) => ({
  role: "toolResult", toolName: "bash", toolCallId: "fixture", content: [{ type: "text", text }], isError,
})

// The real runtime tears down all old handlers before setup and withSession.
function focus(t, queue, options = {}) {
  const saved = process.env.SPEC_SLICES_CONTEXT
  t.after(() => {
    if (saved === undefined) delete process.env.SPEC_SLICES_CONTEXT
    else process.env.SPEC_SLICES_CONTEXT = saved
  })
  const calls = [], prompts = [], notifications = [], sessions = [], commands = []
  let pending
  function create(entries = []) {
    const hooks = {}
    const ctx = {
      cwd: process.cwd(), model, isIdle: () => true, isProjectTrusted: () => !options.untrusted,
      sessionManager: { getEntries: () => entries }, getContextUsage: () => ({ tokens: 42 }),
      hasPendingMessages: () => false, ui: { notify: value => notifications.push(value) },
      async newSession({ setup, withSession, parentSession }) {
        assert.equal(parentSession, undefined)
        if (options.cancel) return { cancelled: true }
        hooks.session_shutdown()
        const records = []
        await setup({ appendCustomEntry(customType, data) { records.push({ type: "custom", customType, data }) } })
        const next = create(records)
        await withSession({ ...next.ctx, sendUserMessage: next.dispatch })
        return { cancelled: false }
      },
    }
    function dispatch(value, opts) {
      assert.equal(sessions.at(-1).ctx, ctx, "stale Pi instance")
      if (!opts?.expandPromptTemplates) return prompts.push(value)
      commands.push(value)
      return hooks[value.slice(1)]("", ctx)
    }
    install({
      on(name, fn) { hooks[name] = fn },
      registerCommand(name, command) { hooks[name] = command.handler },
      sendUserMessage(value, opts) {
        if (opts?.expandPromptTemplates) pending = Promise.resolve().then(() => dispatch(value, opts))
        else dispatch(value, opts)
      },
      async exec(command, args) {
        calls.push([command, ...args])
        if (args[1] === "--episode") return {
          code: options.episodeFailure ? 1 : 0, stdout: "{}", stderr: options.episodeError ?? "",
        }
        return { code: 0, stdout: JSON.stringify(queue.shift()), truncated: options.truncated }
      },
    })
    const session = { ctx, hooks, dispatch }
    sessions.push(session)
    hooks.session_start({ reason: entries.length ? "new" : "startup" }, ctx)
    return session
  }
  create()
  const latest = () => sessions.at(-1)
  const run = (mode, args = "") => latest().hooks["slice-" + mode](args, latest().ctx)
  const end = async (id = "T003.1", tools = [result("ok")], aborted = false) => {
    const { hooks, ctx } = latest()
    await hooks.turn_end({ message: { role: "assistant", stopReason: "toolUse" }, toolResults: tools }, ctx)
    await hooks.turn_end({ message: { role: "assistant", stopReason: "stop",
      content: [{ type: "text", text: "SLICE COMPLETE " + id }] }, toolResults: [] }, ctx)
    hooks.agent_settled({ aborted }, ctx)
    await pending
  }
  return { sessions, prompts, commands, calls, notifications, latest, run, end }
}

test("focus uses a bounded packet and projects only older successful text tools without mutating history", async t => {
  const f = focus(t, [first])
  const { hooks } = f.latest()
  assert.equal(hooks.session_before_compact, undefined)
  const raw = "sensitive log ".repeat(200)
  const messages = [result(raw), result(raw, true), ...Array.from({ length: 4 }, () => result(raw))]
  assert.equal(hooks.context({ messages }), undefined)
  await f.run("focus", "Keep migrations manual.")
  assert.equal(f.calls[0][0], "python3")
  assert.deepEqual(f.calls[0].slice(2), ["--context", "--limit", "6000"])
  assert.match(f.prompts[0], /--expect T003\.1 --checkpoint/)
  assert.match(f.prompts[0], /Keep migrations manual\./)
  assert.match(f.prompts[0], /Confirm compilation/)
  assert.match(f.prompts[0], /# Unit work-order policy[\s\S]+PENDING_THRESHOLD/)
  assert.doesNotMatch(f.prompts[0], /Apply the bundled requirements policy at \.specify/)
  const projected = hooks.context({ messages }).messages
  assert.match(projected[0].content[0].text, /sha256:[a-f0-9]{64}/)
  assert.equal(messages[0].content[0].text, raw)
  assert.deepEqual(projected.slice(1), messages.slice(1))
  await f.end("T003.1", [result(raw), result("private failure", true)])
  assert.equal(f.calls[1][2], "--episode")
  assert.deepEqual(f.calls[1].slice(4), ["--expect", "T003.1"])
  assert.ok(f.calls[1][3].length < 256)
  assert.doesNotMatch(f.calls[1][3], /sensitive|private/)
  assert.match(f.calls[1][3], /error sha256:/)
  assert.equal(hooks.context({ messages }), undefined)
  assert.deepEqual(f.commands, [])
})

test("next uses replacement commands and does not run after cancellation", async t => {
  const f = focus(t, [first])
  await f.run("next", "Do not deploy.")
  assert.equal(f.sessions.length, 2)
  assert.deepEqual(f.commands, ["/slice-focus"])
  assert.match(f.prompts[0], /Do not deploy\./)
  const cancel = focus(t, [first], { cancel: true })
  await cancel.run("next")
  assert.equal(cancel.calls.length, 0)
  assert.equal(cancel.prompts.length, 0)
})

test("flow rotates on progress, keeps user constraints, handles parent review and stops on an empty queue", async t => {
  const review = { packet: { ...second.packet, review_parent: true } }
  const f = focus(t, [first, second, second, review, review, { done: true }])
  await f.run("flow", "No network.")
  await f.end()
  await f.end("T003.2")
  await f.end("T003.2")
  assert.equal(f.sessions.length, 3)
  assert.equal(f.prompts.length, 3)
  assert.ok(f.prompts.every(p => p.includes("No network.")))
  assert.match(f.prompts[2], /"review_parent":true/)
  assert.match(f.notifications.at(-1), /no open tasks/)
  assert.deepEqual(f.commands, ["/slice-next", "/slice-flow", "/slice-next", "/slice-flow", "/slice-next"])
})

test("flow fails closed on invalid, blocked, stale, interrupted, failed, or unchanged work", async t => {
  for (const [queue, opts] of [
    [[first], { untrusted: true }], [[first], { truncated: true }],
    [[{ packet: { task: "T003; touch x" } }]], [[{ ...first, checkpoint: { status: "blocked" } }]],
    [[{ ...first, checkpoint: { status: "verified", valid: false } }]],
  ]) {
    const f = focus(t, queue, opts)
    await f.run("flow")
    assert.equal(f.prompts.length, 0)
  }
  for (const args of [["T002"], ["T003.1", []], ["T003.1", [result("failure", true)]],
      ["T003.1", [result("ok")], true], ["T003.1", [result("x".repeat(2048))]]]) {
    const f = focus(t, [first, second, second], { episodeFailure: true })
    await f.run("flow")
    await f.end(...args)
    assert.equal(f.sessions.length, 1)
  }
  const same = focus(t, [first, first])
  await same.run("flow")
  await same.end()
  assert.match(same.notifications.at(-1), /no forward progress/)
  const changed = focus(t, [first, second, first])
  await changed.run("flow")
  await changed.end()
  assert.equal(changed.prompts.length, 1)
  const interrupted = focus(t, [first, second, second])
  await interrupted.run("flow")
  interrupted.latest().hooks.input({ source: "interactive" })
  await interrupted.end()
  assert.deepEqual(interrupted.commands, [])
})

test("late episode writes never follow a changed queue or prevent confirmed progress", async t => {
  const f = focus(t, [first, second, second], {
    episodeFailure: true,
    episodeError: "Spec Slices | Error | Queue changed or incorrect ID. Expected T003.2. Read --context again.",
  })
  await f.run("flow")
  await f.end("T003.1", [result("x".repeat(2048))])
  assert.equal(f.sessions.length, 2)
  assert.deepEqual(f.calls.filter(c => c[2] === "--episode").map(c => c.at(-1)), ["T003.1"])
  assert.match(f.prompts[1], /revalidate each earlier proof/)
})
