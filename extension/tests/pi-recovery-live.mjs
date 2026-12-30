// Use the real Pi lifecycle with a deterministic loopback model fixture.
// No credentials, GPU, live Pi profile or checkout state are touched.
import assert from "node:assert/strict"
import { spawn, spawnSync } from "node:child_process"
import { createServer } from "node:http"
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { fileURLToPath } from "node:url"
import { createInterface } from "node:readline"

const fallback = process.argv.includes("--fallback")
const typed = process.argv.includes("--typed")
const continuous = process.argv.includes("--continuous")
const root = mkdtempSync(join(tmpdir(), "spec-slices-recovery-pi-"))
const agent = join(root, "agent")
const feature = join(root, "specs", "001-fixture")
const cli = fileURLToPath(new URL("../scripts/slices.py", import.meta.url))
const adapter = fileURLToPath(new URL("../pi/spec-slices.ts", import.meta.url))
const notices = [], stages = []
let modelError
const server = createServer(async (req, res) => {
  const send = payload => res.writeHead(200, { "Content-Type": "application/json" }).end(JSON.stringify(payload))
  try {
    if (req.url === "/v1/models") return send({ data: [{ id: "fixture" }] })
    if (req.url === "/props") return send({ default_generation_settings: { n_ctx: 98304 } })
    let raw = ""
    for await (const chunk of req) raw += chunk
    const payload = JSON.parse(raw)
    if (req.url === "/tokenize") return send({ tokens: Array.from(Buffer.from(payload.content)) })
    assert.equal(req.url, "/v1/chat/completions")
    const messages = JSON.stringify(payload.messages)
    let choice
    let promptTokens = 18900
    const tool = (unit, evidence) => ({
      tool_calls: [{ index: 0, id: "call_" + stages.length, type: "function",
        function: { name: "spec_slices_resume", arguments: JSON.stringify({ after: unit, evidence }) } }],
    })
    if (!stages.length) {
      stages.push("warmup")
      choice = { content: "Fixture history. ".repeat(600) }
    } else if (stages.length === 1) {
      assert.ok(payload.tools.some(entry => entry.function.name === "spec_slices_resume"))
      assert.ok(messages.toLowerCase().includes("use spec_slices_resume"), "the queue prompt prefers structured resume")
      stages.push("pressure")
      promptTokens = 63520
      choice = tool("T045.3", "proof3.txt")
    } else if (fallback && stages.at(-1) === "pressure") {
      assert.match(messages, /awaiting_context_recovery/)
      stages.push("settle-before-manual-compaction")
      promptTokens = 63520
      choice = { content: "Fixture allows the host to handle recovery." }
    } else if (["pressure", "settle-before-manual-compaction"].includes(stages.at(-1))) {
      if (fallback) assert.match(messages, /awaiting_fresh_usage/)
      assert.match(messages, /fixture-compaction-summary/)
      stages.push("resume3")
      choice = tool("T045.3", "proof3.txt")
    } else if (stages.at(-1) === "resume3") {
      assert.match(messages, /context_recovered/)
      assert.match(messages, fallback ? /manual/ : /threshold/)
      assert.match(messages, /T045\.4/)
      stages.push("resume4")
      choice = tool("T045.4", "proof4.txt")
    } else if (continuous && stages.at(-1) === "next-unit-visible") {
      assert.match(messages, /Next eligible task: T045/)
      const checkpoint = payload.messages.flatMap(item => Array.isArray(item.content) ?
        item.content.map(c => c.text) : [item.content]).findLast(text =>
        typeof text === "string" && text.includes("A completed verification produced this checkpoint"))
      assert.ok(checkpoint, "continuation must carry a verified checkpoint")
      assert.match(checkpoint, /"after":"T045\.4".*"next":"T045\.5"/)
      stages.push("close-parent")
      choice = { tool_calls: [{ index: 0, id: "close_parent", type: "function",
        function: { name: "edit", arguments: JSON.stringify({ path: "specs/001-fixture/tasks.md",
          edits: [{ oldText: "- [ ] T045", newText: "- [x] T045" }],
        }) } }] }
    } else if (continuous && stages.at(-1) === "close-parent") {
      stages.push("parent-closed")
      choice = { content: "The fixture task is complete." }
    } else {
      assert.match(messages, /T045\.5/)
      stages.push("next-unit-visible")
      choice = { content: "Fixture reached T045.5." }
    }
    const event = (choices, fields = {}) => res.write("data: " + JSON.stringify({
      id: "chatcmpl-fixture", object: "chat.completion.chunk", created: 1720000000,
      model: "fixture", choices, ...fields,
    }) + "\n\n")
    res.writeHead(200, { "Content-Type": "text/event-stream" })
    event([{ index: 0, delta: { role: "assistant", ...choice }, finish_reason: null }])
    event([{ index: 0, delta: {}, finish_reason: choice.tool_calls ? "tool_calls" : "stop" }])
    event([], { usage: { prompt_tokens: promptTokens, completion_tokens: 75, total_tokens: promptTokens + 75 } })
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
  mkdirSync(join(root, ".specify"))
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve))
  const url = "http://127.0.0.1:" + server.address().port
  const model = { id: "fixture", name: "fixture", reasoning: false, input: ["text"],
    cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: 98304, maxTokens: 32768 }
  writeFileSync(join(agent, "models.json"), JSON.stringify({ providers: {
    fixture: { baseUrl: url + "/v1", apiKey: "fixture", api: "openai-completions", models: [model] },
  } }))
  writeFileSync(join(agent, "settings.json"), JSON.stringify({ defaultProvider: "fixture", defaultModel: "fixture",
    compaction: { enabled: !fallback, reserveTokens: 34816, keepRecentTokens: 300 },
  }))
  writeFileSync(join(root, ".specify/spec-slices.json"), '{"limit":1800}')
  writeFileSync(join(feature, "tasks.md"), "- [ ] T045 [US1] E2E acceptance\n")
  writeFileSync(join(feature, "task-units.json"), JSON.stringify({ T045: Array.from({ length: 8 }, (_, i) =>
    ["Scenario " + (i + 1), "Verify browser matrix"]) }))
  for (let unit of [3, 4]) writeFileSync(join(root, "proof" + unit + ".txt"), "Four browser checks passed\n")
  const criterion = "- FR-045: The required fixture scenario passes."
  writeFileSync(join(feature, "spec.md"), "# Specification\n\n" + criterion + "\n")
  const report = '<testsuite><testcase classname="Browser" name="required"/></testsuite>'
  const producer = [
    "import os, sys",
    "from pathlib import Path",
    "with Path('checks-ran').open('a') as log: log.write(sys.argv[1])",
    "if 'SPEC_SLICES_GATE_JUNIT' in os.environ:",
    "    Path(os.environ['SPEC_SLICES_GATE_JUNIT']).write_text(" + JSON.stringify(report) + ")",
  ].join("\n")
  writeFileSync(join(root, "fixture.py"), producer)
  const checks = Object.fromEntries([3, 4].map(unit => {
    const check = { id: "matrix", argv: ["python3", "fixture.py", String(unit)] }
    if (typed) Object.assign(check, {
      inputs: ["fixture.py"],
      criterion: { id: "FR-045", source: "specs/001-fixture/spec.md", text: criterion },
      junit: { min_passed: 1, required_cases: ["Browser#required"] },
    })
    return ["T045." + unit, [check]]
  }))
  writeFileSync(join(feature, "unit-checks.json"), JSON.stringify(checks))
  const env = { ...process.env, PI_CODING_AGENT_DIR: agent, XDG_STATE_HOME: join(root, "state") }
  for (const key of Object.keys(env)) if (key.startsWith("SPEC_SLICES_")) delete env[key]
  const offline = (...args) => {
    const run = spawnSync("python3", [cli, ...args], { cwd: root, env, encoding: "utf8" })
    assert.equal(run.status, 0, run.stderr)
    return JSON.parse(run.stdout)
  }
  offline("--approve-checks", offline("--check-plan").sha256)
  const summarizer = join(root, "compaction-fixture.ts")
  writeFileSync(summarizer, `export default function(pi) {
    pi.on("session_before_compact", event => ({compaction: {
      summary: "fixture-compaction-summary",
      firstKeptEntryId: event.preparation.firstKeptEntryId,
      tokensBefore: event.preparation.tokensBefore,
    }}))
  }`)
  child = spawn("pi", ["--mode", "rpc", "--no-session", "--approve", "--offline", "--no-skills", "--no-mcp",
    "--no-extensions", "--extension", adapter, "--extension", summarizer, "--provider", "fixture", "--model", "fixture"],
  { cwd: root, env })
  const timer = setTimeout(() => child.kill(), 40000)
  child.stderr.on("data", data => process.stderr.write(data))
  const send = (id, message) => child.stdin.write(JSON.stringify({ type: "prompt", id, message }) + "\n")
  let submitted = false
  try {
    send("warmup", "Warm up the fixture with a long transcript.")
    for await (const line of createInterface({ input: child.stdout })) {
      const event = JSON.parse(line)
      if (event.type === "response") assert.ok(event.success, line)
      if (event.type === "message_end" && event.message.role === "toolResult") {
        notices.push(JSON.stringify(event.message.content))
      }
      if (event.type !== "agent_settled") continue
      if (!submitted) {
        submitted = true
        send("recovery", continuous ? "Spec Slices: continue until the queue is complete." :
          "Use Spec Slices to advance the fixture queue.")
        continue
      }
      if (stages.includes("next-unit-visible")) break
    }
    if (modelError) throw modelError
    assert.deepEqual(stages, ["warmup", "pressure", ...(fallback ? ["settle-before-manual-compaction"] : []),
      "resume3", "resume4", "next-unit-visible", ...(continuous ? ["close-parent", "parent-closed"] : [])])
    if (continuous) assert.match(readFileSync(join(feature, "tasks.md"), "utf8"), /\[x\] T045/)
    assert.ok(notices.some(notice => notice.includes("awaiting_context_recovery") && notice.includes("63595")))
    assert.ok(notices.some(notice => notice.includes("context_recovered")))
    assert.equal(readFileSync(join(root, "checks-ran"), "utf8"), "34")
    if (typed) {
      const state = join(root, "state", "spec-slices-verification")
      const receipts = readdirSync(state).flatMap(work =>
        readdirSync(join(state, work)).filter(name => name.startsWith("verify-")).map(name =>
          JSON.parse(readFileSync(join(state, work, name, "result.json"), "utf8"))))
      const receipt = receipts.find(item => item.unit === "T045.4")
      assert.equal(receipt.schema, "spec-slices/gate-receipt/v1")
      assert.equal(receipt.status, "passed")
      assert.equal(receipt.handoff_evidence, "proof4.txt")
      const reused = offline("--gate-unit", "T045.4", "--receipt", receipt.receipt_id)
      assert.equal(reused.executed, 0)
      assert.equal(readFileSync(join(root, "checks-ran"), "utf8"), "34")
    }
    const trigger = fallback ? "the idle adapter's request" : "the native threshold"
    console.log("Real Pi compacted at " + trigger + ", resumed T045.3 and advanced via T045.4 to T045.5.")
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
