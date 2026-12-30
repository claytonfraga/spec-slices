// Exercise the real coordinator, CLI, lease and resume tool. Only the model is simulated.
import assert from "node:assert/strict"
import { execFileSync, spawn } from "node:child_process"
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { createServer } from "node:http"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { createInterface } from "node:readline"
import { fileURLToPath } from "node:url"

const adapter = fileURLToPath(new URL("../pi/spec-slices.ts", import.meta.url))
const script = fileURLToPath(new URL("../scripts/slices.py", import.meta.url))
const root = mkdtempSync(join(tmpdir(), "pi-assisted-"))
const agent = join(root, "agent")
const feature = join(root, "specs/001-demo")
const tasks = join(feature, "tasks.md")
const original = "- [ ] T001 [US1] src/a.ts\n- [ ] T002 [US1] src/b.ts\n" +
  "- [ ] T003 [US2] src/c.ts\n- [ ] T004a-UI [US2] src/d.ts\n"
const reason = "Finish the requested UI"
const calls = []
let child, failure, selected, version, worker

function reply(payload) {
  assert.equal(payload.model, "fixture")
  const stage = calls.length
  function tool(name, args) {
    calls.push(name)
    return { tool_calls: [{ index: 0, id: "call_" + stage, type: "function",
      function: { name, arguments: JSON.stringify(args) } }] }
  }
  if (stage === 0) {
    assert.ok(payload.tools.some(t => t.function.name === "spec_slices_select"), "No native selection tool")
    assert.match(JSON.stringify(payload.messages), /spec_slices_select/)
    assert.match(JSON.stringify(payload.messages), /Suggested task: T003/)
    return tool("spec_slices_select", { operation: "candidates" })
  }
  if (stage === 4) return tool("spec_slices_select", { operation: "release" })
  const last = payload.messages.at(-1)
  assert.equal(last.role, "tool")
  const text = typeof last.content === "string" ? last.content : last.content.map(c => c.text).join("")
  assert.match(text, /^\s*\{/)
  const result = JSON.parse(text)
  if (stage === 1) {
    assert.equal(result.harness, "Pi session")
    assert.equal(result.model, "fixture")
    assert.equal(result.execution, "current-session")
    assert.equal(result.capacity, 1)
    assert.equal(result.available, 1)
    assert.ok(!("telemetry" in result || "hardware" in result || "metrics" in result))
    assert.deepEqual(result.active, [])
    assert.deepEqual(result.selected, ["T003"])
    assert.deepEqual(result.eligible, ["T003", "T004a-UI"])
    const choice = result.candidates.find(c => c.eligible && c.title.includes("src/d.ts"))
    assert.equal(choice?.task, "T004a-UI")
    selected = choice.task
    version = result.queue_version
    assert.match(version, /^[0-9a-f]{64}$/)
    return tool("spec_slices_select", { operation: "claim", task: selected, queue_version: version, reason })
  }
  if (stage === 2) {
    assert.equal(result.claimed, true)
    assert.deepEqual(result.selected, [selected])
    worker = result.reservation.worker
    assert.match(worker, /^pi-[a-f0-9]+$/)
    assert.deepEqual(result.reservation.choice, {
      task: selected, worker, queue_version: version, revision: null, reason,
    })
    return tool("spec_slices_resume", { worker_id: worker })
  }
  if (stage === 5) {
    assert.equal(result.released, selected)
    calls.push("released")
    return { content: "Work released." }
  }
  assert.equal(stage, 3, "unexpected repeated provider call")
  assert.equal(result.task, selected)
  assert.equal(result.unit, "T004a-UI.1")
  assert.equal(result.status, " ")
  assert.equal(result.action, "Implement UI")
  calls.push("resumed")
  return { content: "Reserved UI work remains open." }
}

const server = createServer(async (req, res) => {
  try {
    assert.equal(req.url, "/fixture/v1/chat/completions")
    let raw = ""
    for await (const chunk of req) raw += chunk
    const delta = reply(JSON.parse(raw))
    res.writeHead(200, { "Content-Type": "text/event-stream" })
    const event = (choices, fields = {}) => res.write("data: " + JSON.stringify({
      id: "chatcmpl-fixture", object: "chat.completion.chunk", created: 1720000000,
      model: "fixture", choices, ...fields,
    }) + "\n\n")
    event([{ index: 0, delta: { role: "assistant", ...delta }, finish_reason: null }])
    event([{ index: 0, delta: {}, finish_reason: delta.tool_calls ? "tool_calls" : "stop" }])
    event([], { usage: { prompt_tokens: 200, completion_tokens: 20, total_tokens: 220 } })
    res.end("data: [DONE]\n\n")
  } catch (error) {
    failure ??= error
    res.writeHead(400).end(String(error))
  }
})

try {
  mkdirSync(agent)
  mkdirSync(feature, { recursive: true })
  writeFileSync(tasks, original)
  writeFileSync(join(feature, "task-order.json"), JSON.stringify({
    version: 1, mode: "pull", selection: "assisted", blocked: { T001: "External review" },
    requires: { T001: [], T002: ["T001"], T003: [], "T004a-UI": [] },
  }))
  writeFileSync(join(feature, "task-units.json"), '{"T004a-UI":[["Implement UI","Test UI"]]}')
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve))
  const baseUrl = "http://127.0.0.1:" + server.address().port + "/fixture/v1"
  writeFileSync(join(agent, "models.json"), JSON.stringify({ providers: { fixture: {
    baseUrl, apiKey: "fixture", api: "openai-completions",
    models: [{ id: "fixture", name: "fixture", reasoning: false, input: ["text"],
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: 98304, maxTokens: 8192 }],
  } } }))
  writeFileSync(join(agent, "settings.json"), '{"retry":{"enabled":false}}')
  const env = { ...process.env, PI_CODING_AGENT_DIR: agent, TMPDIR: root, XDG_STATE_HOME: join(root, "state") }
  for (const key of Object.keys(env)) if (key.startsWith("SPEC_SLICES_") || key.startsWith("CODEX_")) delete env[key]
  child = spawn("pi", ["--mode", "rpc", "--no-session", "--approve", "--offline", "--no-skills",
    "--no-mcp", "--no-extensions", "--extension", adapter, "--provider", "fixture", "--model", "fixture"],
  { cwd: root, env })
  const timer = setTimeout(() => child.kill(), 30000)
  child.stderr.on("data", data => process.stderr.write(data))
  try {
    child.stdin.write(JSON.stringify({ type: "prompt", id: "queue",
      message: "Spec Slices: continue until the queue is complete." }) + "\n")
    const offline = (...args) => JSON.parse(execFileSync("python3", [script, ...args], { cwd: root, env }))
    let turns = 0
    for await (const line of createInterface({ input: child.stdout })) {
      const event = JSON.parse(line)
      if (event.type === "response") assert.ok(event.success, line)
      if (event.type === "agent_settled") {
        assert.equal(event.aborted, false)
        if (failure || ++turns === 2) break
        assert.deepEqual(offline("--queue-state").active, [selected])
        child.stdin.write(JSON.stringify({ type: "prompt", id: "release",
          message: "Release the Spec Slices reservation without changing tasks." }) + "\n")
      }
    }
    if (failure) throw failure
    assert.equal(turns, 2, "Pi did not settle")
    assert.deepEqual(calls, ["spec_slices_select", "spec_slices_select", "spec_slices_resume",
      "resumed", "spec_slices_select", "released"])
    const queue = offline("--queue-state")
    assert.deepEqual(queue.active, [])
    assert.deepEqual(queue.completed, [])
    assert.deepEqual(queue.eligible, ["T003", selected])
    assert.equal(queue.open, 4)
    assert.equal(readFileSync(tasks, "utf8"), original)
    console.log("Real Pi selected T004a-UI in the current session, resumed T004a-UI.1 and released it. All tasks remain open.")
  } finally { clearTimeout(timer) }
} finally {
  if (child && child.exitCode === null && child.signalCode === null) {
    child.kill()
    await new Promise(resolve => child.once("exit", resolve))
  }
  server.closeAllConnections()
  await new Promise(resolve => server.close(resolve))
  rmSync(root, { recursive: true, force: true })
}
