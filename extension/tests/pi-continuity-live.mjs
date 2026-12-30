// Reproduce the T026 -> T027 turn boundary in real Pi, using a loopback model.
import assert from "node:assert/strict"
import { spawn } from "node:child_process"
import { createServer } from "node:http"
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { createInterface } from "node:readline"
import { fileURLToPath } from "node:url"

const baseline = process.env.SPEC_SLICES_BASELINE_ADAPTER
const adapter = baseline || fileURLToPath(new URL("../pi/spec-slices.ts", import.meta.url))
const pull = process.argv.includes("--pull")
const stalled = process.argv.includes("--stalled")
const limited = process.argv.includes("--length")
const failed = process.argv.includes("--provider-error")
const aborted = process.argv.includes("--abort")
const root = mkdtempSync(join(tmpdir(), "spec-slices-continuity-pi-"))
const agent = join(root, "agent")
const feature = join(root, "specs", "001-fixture")
const tasks = join(feature, "tasks.md")
const stages = []
let modelError
const server = createServer(async (req, res) => {
  try {
    assert.equal(req.url, "/v1/chat/completions")
    let raw = ""
    for await (const chunk of req) raw += chunk
    const payload = JSON.parse(raw)
    const messages = JSON.stringify(payload.messages)
    const stage = stages.length
    if (pull && stage === 0) assert.match(messages, /First eligible task: T026/)
    const task = stage < 2 ? "T026" : "T027"
    let delta
    if (stage === 1 && (failed || aborted)) {
      stages.push(failed ? "provider-error" : "user-abort")
      if (failed) return res.writeHead(400).end("Fixture provider rejected the request")
      child.stdin.write(JSON.stringify({ type: "abort", id: "user-stop" }) + "\n")
      return
    }
    if (stage === 0 || (stage === 2 && !stalled)) {
      if (stage === 2) assert.match(messages, /Next eligible task: T027/)
      delta = { tool_calls: [{ index: 0, id: "call_" + stage, type: "function",
        function: { name: "bash", arguments: JSON.stringify({
          command: 'python3 fixture.py ' + task,
        }) } }] }
    } else {
      if (stage >= 2) assert.match(messages, /Next eligible task: T027/)
      assert.ok(stage <= 3, "unexpected repeated provider call")
      delta = { content: stage === 1 ? "T026 verified. Will continue with T027 later." : "Turn finished." }
    }
    stages.push(delta.tool_calls ? "close-" + task : "stop-" + task)
    res.writeHead(200, { "Content-Type": "text/event-stream" })
    const event = (choices, fields = {}) => res.write("data: " + JSON.stringify({
      id: "chatcmpl-fixture", object: "chat.completion.chunk", created: 1720000000,
      model: "fixture", choices, ...fields,
    }) + "\n\n")
    event([{ index: 0, delta: { role: "assistant", ...delta }, finish_reason: null }])
    event([{ index: 0, delta: {}, finish_reason: delta.tool_calls ? "tool_calls" : limited && stage === 1 ? "length" : "stop" }])
    event([], { usage: { prompt_tokens: 200, completion_tokens: 20, total_tokens: 220 } })
    res.end("data: [DONE]\n\n")
  } catch (error) {
    modelError = error
    res.writeHead(400).end(String(error))
  }
})

let child
try {
  mkdirSync(agent)
  mkdirSync(feature, { recursive: true })
  const waiting = "- [ ] T025 [US3] Waiting for an external dependency\n"
  writeFileSync(tasks, (pull ? waiting : "") + "- [ ] T026 Verify reading notifications\n- [ ] T027 Verify notifications list\n")
  writeFileSync(join(feature, "task-order.json"), JSON.stringify({
    version: 1, requires: { T027: ["T026"] },
    ...(pull ? { mode: "pull", blocked: { T025: "External review" } } : {}),
  }))
  writeFileSync(join(root, "fixture.py"), [
    "import sys",
    "from pathlib import Path",
    'task = sys.argv[1]',
    'tasks = Path("specs/001-fixture/tasks.md")',
    'original = tasks.read_text()',
    'assert "- [ ] " + task in original, "duplicated verification"',
    'if task == "T027": assert "- [x] T026" in original',
    'with Path("checks-ran").open("a") as log: log.write(task + "\\n")',
    'tasks.write_text(original.replace("- [ ] " + task, "- [x] " + task))',
  ].join("\n"))
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve))
  const url = "http://127.0.0.1:" + server.address().port
  writeFileSync(join(agent, "models.json"), JSON.stringify({ providers: { fixture: {
    baseUrl: url + "/v1", apiKey: "fixture", api: "openai-completions",
    models: [{ id: "fixture", name: "fixture", reasoning: false, input: ["text"],
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: 98304, maxTokens: 32768 }],
  } } }))
  writeFileSync(join(agent, "settings.json"), '{"retry":{"enabled":false}}')
  const env = { ...process.env, PI_CODING_AGENT_DIR: agent, XDG_STATE_HOME: join(root, "state") }
  for (const key of Object.keys(env)) if (key.startsWith("SPEC_SLICES_")) delete env[key]
  child = spawn("pi", ["--mode", "rpc", "--no-session", "--approve", "--offline", "--no-skills",
    "--no-mcp", "--no-extensions", "--extension", adapter, "--provider", "fixture", "--model", "fixture"],
  { cwd: root, env })
  const timer = setTimeout(() => child.kill(), 25000)
  child.stderr.on("data", data => process.stderr.write(data))
  try {
    child.stdin.write(JSON.stringify({ type: "prompt", id: "queue",
      message: "Spec Slices: continue until the queue is complete." }) + "\n")
    let settled = false
    for await (const line of createInterface({ input: child.stdout })) {
      const event = JSON.parse(line)
      if (event.type === "response") assert.ok(event.success, line)
      if (event.type === "agent_settled") {
        assert.equal(event.aborted, aborted)
        settled = true
        break
      }
    }
    if (modelError) throw modelError
    assert.ok(settled, "Pi did not settle")
    const taskRemains = baseline || stalled || failed || aborted
    assert.deepEqual(stages, ["close-T026", ...(aborted ? ["user-abort"] : failed ? ["provider-error"] :
      ["stop-T026", ...(baseline ? [] : stalled ? ["stop-T027", "stop-T027"] : ["close-T027", "stop-T027"])])])
    assert.equal(readFileSync(join(root, "checks-ran"), "utf8"),
      taskRemains ? "T026\n" : "T026\nT027\n")
    assert.match(readFileSync(tasks, "utf8"), taskRemains ? /\[ \] T027/ : /\[x\] T027/)
    if (pull) assert.ok(readFileSync(tasks, "utf8").startsWith(waiting))
    console.log(pull ? "Real Pi pulled T026 and T027 without closing blocked T025." :
      baseline ? "Baseline settled with T027 open." :
      stalled ? "Real Pi bounded retries and retained T027 open." :
      failed ? "Real Pi reported a provider failure and preserved T027." :
      aborted ? "Real Pi honored the user abort and preserved T027." :
      limited ? "Real Pi continued to T027 after an output-length stop." :
        "Real Pi continued after T026 and closed T027, with one verification per task.")
  } finally {
    clearTimeout(timer)
  }
} finally {
  if (child && child.exitCode === null && child.signalCode === null) {
    child.kill()
    await new Promise(resolve => child.once("exit", resolve))
  }
  server.closeAllConnections()
  await new Promise(resolve => server.close(resolve))
  rmSync(root, { recursive: true, force: true })
}
