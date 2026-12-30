// Real Pi processes, Git worktrees and CLI. Only the provider and slot counts are fixtures.
import assert from "node:assert/strict"
import { execFileSync, spawn } from "node:child_process"
import { createServer } from "node:http"
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { createInterface } from "node:readline"
import { fileURLToPath } from "node:url"

const adapter = fileURLToPath(new URL("../pi/spec-slices.ts", import.meta.url))
const root = mkdtempSync(join(tmpdir(), "pi-adaptive-"))
const cwd = join(root, "repo")
const agent = join(root, "agent")
const feature = join(cwd, "specs/001-example")
const tasks = join(feature, "tasks.md")
const ids = ["T101", "T102", "T103", "T104"]
const calls = []
const waiting = new Map()
let child, report, failure
const server = createServer(async (req, res) => {
  try {
    assert.equal(req.url, "/fixture/v1/chat/completions")
    let raw = ""
    for await (const chunk of req) raw += chunk
    const payload = JSON.parse(raw)
    assert.equal(payload.model, "fixture")
    const messages = JSON.stringify(payload.messages)
    const id = messages.match(/Implement only (T\d+) of US/)?.[1]
    const finish = () => {
      res.writeHead(200, { "Content-Type": "text/event-stream" })
      function event(choices, fields = {}) {
        res.write("data: " + JSON.stringify({ id: "fixture", object: "chat.completion.chunk",
          created: 1720000000, model: "fixture", choices, ...fields }) + "\n\n")
      }
      event([{ index: 0, delta: { role: "assistant", content: "No edits." }, finish_reason: null }])
      event([{ index: 0, delta: {}, finish_reason: "stop" }])
      event([], { usage: { prompt_tokens: 200, completion_tokens: 20, total_tokens: 220 } })
      res.end("data: [DONE]\n\n")
    }
    if (!id) {
      report = messages
      finish()
      return
    }
    assert.ok(ids.includes(id) && !calls.includes(id), "Duplicate or unexpected task " + id)
    calls.push(id)
    waiting.set(id, finish)
    // Keep two requests in flight. The fourth must start as soon as one finishes.
    if (calls.length === 3) {
      assert.deepEqual([...calls].sort(), ids.slice(0, 3).sort())
      waiting.get("T101")()
      waiting.delete("T101")
    } else if (calls.length === 4) {
      assert.equal(id, "T104")
      for (const send of waiting.values()) send()
      waiting.clear()
    }
  } catch (error) {
    failure = error
    res.writeHead(400).end(String(error))
  }
})
try {
  mkdirSync(agent)
  mkdirSync(feature, { recursive: true })
  const original = ids.map((id, i) => "- [ ] " + id + " [US" + (i < 2 ? 10 : 20) + "] src/" + i + ".ts\n").join("")
  writeFileSync(tasks, original)
  writeFileSync(join(feature, "task-order.json"), '{"version":1,"mode":"pull"}')
  const git = (...args) => execFileSync("git", args, { cwd, encoding: "utf8" })
  git("init", "-q")
  git("add", "specs")
  git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid", "commit", "-qm", "Fixture")
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve))
  const baseUrl = "http://127.0.0.1:" + server.address().port + "/fixture/v1"
  writeFileSync(join(agent, "models.json"), JSON.stringify({ providers: { fixture: {
    baseUrl, apiKey: "fixture", api: "openai-completions",
    models: [{ id: "fixture", name: "fixture", reasoning: false, input: ["text"],
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: 98304, maxTokens: 8192 }],
  } } }))
  writeFileSync(join(agent, "settings.json"), '{"retry":{"enabled":false}}')
  const env = { ...process.env, PI_CODING_AGENT_DIR: agent, TMPDIR: root, XDG_STATE_HOME: join(root, "state") }
  for (const k of Object.keys(env)) if (k.startsWith("SPEC_SLICES_") || k.startsWith("CODEX_")) delete env[k]
  env.SPEC_SLICES_CONTEXT = '{"isolated_workers":3}'
  child = spawn("pi", ["--mode", "rpc", "--no-session", "--approve", "--offline", "--no-skills",
    "--no-mcp", "--no-extensions", "--extension", adapter, "--provider", "fixture", "--model", "fixture"],
    { cwd, env })
  const timer = setTimeout(() => child.kill(), 45000)
  child.stderr.on("data", data => process.stderr.write(data))
  const prompt = message => child.stdin.write(JSON.stringify({ type: "prompt", message }) + "\n")
  try {
    prompt("Measure usage.")
    let turns = 0
    for await (const line of createInterface({ input: child.stdout })) {
      const event = JSON.parse(line)
      if (event.type === "response") assert.ok(event.success, line)
      if (event.type !== "agent_settled") continue
      if (++turns === 2) break
      prompt("Spec Slices: implement the queue")
    }
    if (failure) throw failure
    assert.equal(turns, 2, "Timed out. Calls " + calls)
    assert.deepEqual([...calls].sort(), [...ids].sort(), String(report).slice(-1450))
    assert.match(report, /Spec Slices worker results/)
    assert.equal(git("worktree", "list", "--porcelain").match(/^worktree /gm).length, 5)
    assert.equal(readFileSync(tasks, "utf8"), original)
    assert.equal(git("status", "--porcelain"), "")
    console.log("Pi ran T101, T102, T103 concurrently and pulled T104 before the other workers completed.")
  } finally { clearTimeout(timer) }
} finally {
  if (child && child.exitCode === null && child.signalCode === null) {
    child.kill()
    await new Promise(resolve => child.once("exit", resolve))
  }
  server.closeAllConnections()
  server.close()
  rmSync(root, { recursive: true, force: true })
}
