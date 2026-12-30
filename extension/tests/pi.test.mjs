import assert from "node:assert/strict"
import test from "node:test"
import { fileURLToPath } from "node:url"
import install from "../pi/spec-slices.ts"

const script = fileURLToPath(new URL("../scripts/slices.py", import.meta.url))
const model = { id: "local", provider: "fixture", baseUrl: "http://localhost:8080/v1",
  contextWindow: 65536, maxTokens: 4096 }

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

function host(t) {
  isolateEnvironment(t)
  const hooks = {}, tools = {}, commands = {}, calls = [], notices = []
  const ctx = {
    isProjectTrusted: () => true, isIdle: () => true, cwd: process.cwd(),
    model, getContextUsage: () => ({ tokens: 114 }),
    ui: { notify(...args) { notices.push(args) } },
  }
  let response
  install({
    registerCommand(name, command) { commands[name] = command.handler },
    registerTool(tool) { tools[tool.name] = tool },
    on(name, handler) { hooks[name] = handler },
    async exec(...args) { calls.push(args); return response },
  })
  return { hooks, tools, commands, ctx, calls, notices, respond(result) { response = result } }
}

test("only explicit Spec Slices requests receive guidance and never trigger work", t => {
  const { commands, tools, hooks, calls } = host(t)
  assert.deepEqual(Object.keys(commands).sort(), ["slice-assess", "slice-budget", "slice-verify"])
  assert.deepEqual(Object.keys(tools), ["spec_slices_assess"])
  const start = hooks.before_agent_start
  const request = { systemPrompt: "Project constraints", messageType: "user", prompt: "Use Spec Slices" }
  const { systemPrompt } = start(request)
  assert.match(systemPrompt, /^Project constraints[\s\S]+spec_slices_assess/)
  assert.match(systemPrompt, /requirements policy at[\s\S]+guidance[\/]requirements\.md/)
  assert.match(systemPrompt, /--task ID.*--facts ID/)
  assert.equal(start({ ...request, prompt: "Review my code" }), undefined)
  assert.equal(start({ messageType: "custom" }), undefined)
  assert.equal(calls.length, 0)
})

test("command and tool relay CLI assessments, including uncertainty", async t => {
  const { commands, tools, ctx, calls, notices, respond } = host(t)
  const levels = { fits: "info", slice: "info", unknown: "warning", empty: "warning" }
  for (const [status, level] of Object.entries(levels)) {
    const message = status === "fits" ? "A especificação cabe. Pode desenvolver sem fatiar." : status
    const report = { status, message, count: 123 }
    respond({ code: 0, stdout: JSON.stringify(report) })
    await commands["slice-assess"]("", ctx)
    assert.deepEqual(notices.at(-1), [message, level])
    const { signal } = new AbortController()
    const result = await tools.spec_slices_assess.execute("id", {}, signal, undefined, ctx)
    assert.deepEqual(JSON.parse(result.content[0].text), report)
    assert.deepEqual(result.details, report)
    assert.equal(calls.at(-1)[2].signal, signal)
    assert.equal(JSON.parse(process.env.SPEC_SLICES_PI).used, 114)
  }
  for (const [binary, argv, options] of calls) {
    assert.equal(binary, "python3")
    assert.deepEqual(argv, ["-B", script, "--assess", "-q"])
    assert.equal(options.cwd, ctx.cwd)
  }
})

test("assessment rejects invalid arguments, untrusted execution, cancellation and invalid reports", async t => {
  const { commands, tools, ctx, calls, notices, respond } = host(t)
  const untrusted = { ...ctx, isProjectTrusted: () => false }
  const run = commands["slice-assess"]
  const tool = tools.spec_slices_assess.execute
  await run("--review", ctx)
  await run("", untrusted)
  await assert.rejects(tool("id", {}, undefined, undefined, untrusted))
  await assert.rejects(tool("id", {}, AbortSignal.abort(), undefined, ctx))
  assert.equal(calls.length, 0)
  for (const outcome of [{ killed: true }, { truncated: true }, { code: 2, stderr: "failure" },
      { stdout: "{" }, { stdout: '{"status":"fits"}' }, { stdout: '{"status":"other","message":"ok"}' }]) {
    respond({ code: 0, stdout: '{"status":"fits","message":"ok"}', ...outcome })
    await assert.rejects(tool("id", {}, undefined, undefined, ctx))
    await run("", ctx)
    assert.equal(notices.at(-1)[1], "warning")
  }
})

test("session metadata refreshes for shell tools without exposing credentials", t => {
  const { ctx, hooks } = host(t)
  hooks.session_start({}, ctx)
  assert.equal(JSON.parse(process.env.SPEC_SLICES_PI).url, "http://localhost:8080")
  for (const baseUrl of ["http://secret@localhost/", "http://localhost/v1?key=secret", "https://example.org/secret"]) {
    hooks.user_bash({}, { ...ctx, model: { ...model, baseUrl, headers: { key: "secret" } } })
    assert.doesNotMatch(process.env.SPEC_SLICES_PI, /secret/)
    assert.equal(JSON.parse(process.env.SPEC_SLICES_PI).url, "")
  }
  hooks.tool_call({ toolName: "bash" }, { ...ctx, getContextUsage: () => ({ tokens: 0 }) })
  assert.equal(JSON.parse(process.env.SPEC_SLICES_PI).used, 0)
  hooks.session_shutdown()
  assert.equal(process.env.SPEC_SLICES_PI, undefined)
})

test("manual verification requires one exact ID in a trusted idle project", async t => {
  const { commands, ctx, calls, notices, respond } = host(t)
  const verify = commands["slice-verify"]
  await verify("T003.1", { ...ctx, isProjectTrusted: () => false })
  await verify("T003.1", { ...ctx, isIdle: () => false })
  await verify("T003.1 --bad", ctx)
  assert.equal(calls.length, 0)
  respond({ code: 1, stdout: '{"unit":"T003.1","status":"failed"}', stderr: "" })
  await verify("T003.1", ctx)
  assert.equal(calls[0][0], "python3")
  assert.deepEqual(calls[0][1], ["-B", script, "--verify-unit", "T003.1"])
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
    registerTool() {},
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
  assert.deepEqual(calls[0].args.slice(2), ["--budget"])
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
  assert.deepEqual(calls[1].args.slice(2), ["--budget", "--explain"])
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
      on() {}, registerTool() {},
      registerCommand(name, command) { if (name === "slice-budget") run = command.handler },
      async exec() { return result },
    })
    await run("", ctx)
    assert.equal(notices.at(-1)[1], "warning")
  }
  assert.equal(JSON.parse(process.env.SPEC_SLICES_PI).used, null)
})
