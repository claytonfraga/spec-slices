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
  for (const name of ["SPEC_SLICES_PI", "SPEC_SLICES_URL"]) {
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
