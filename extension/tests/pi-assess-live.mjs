// Run real Pi and the Python CLI. Only the model is a local fixture.
import assert from "node:assert/strict"
import { execFile } from "node:child_process"
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { createServer } from "node:http"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { fileURLToPath } from "node:url"
import { promisify } from "node:util"

const adapter = fileURLToPath(new URL("../pi/spec-slices.ts", import.meta.url))
const root = mkdtempSync(join(tmpdir(), "pi-assess-"))
const agent = join(root, "agent")
const feature = join(root, "specs/001-demo")
const spec = join(feature, "spec.md")
const original = "# Devolução\nO usuário recebe um comprovante ao devolver o livro.\n"
let failure, report, requests = 0

function reply(payload) {
  assert.equal(payload.model, "fixture")
  if (++requests === 1) {
    assert.ok(payload.tools.some(t => t.function.name === "spec_slices_assess"))
    assert.match(JSON.stringify(payload.messages), /spec_slices_assess/)
    return { tool_calls: [{ index: 0, id: "call_1", type: "function",
      function: { name: "spec_slices_assess", arguments: "{}" } }] }
  }
  assert.equal(requests, 2, "Unexpected follow-up")
  const last = payload.messages.at(-1)
  assert.equal(last.role, "tool")
  const text = typeof last.content === "string" ? last.content : last.content.map(c => c.text).join("")
  assert.match(text, /^\s*\{/)
  report = JSON.parse(text)
  assert.equal(report.status, "fits", text)
  assert.equal(report.harness, "Pi session")
  assert.equal(report.model, "fixture")
  assert.equal(report.effective_ctx, 98304)
  assert.match(report.message, /cabe.*sem fatiar/is)
  return { content: report.message }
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
  writeFileSync(spec, original)
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve))
  const baseUrl = "http://127.0.0.1:" + server.address().port + "/fixture/v1"
  writeFileSync(join(agent, "models.json"), JSON.stringify({ providers: { fixture: {
    baseUrl, apiKey: "fixture", api: "openai-completions",
    models: [{ id: "fixture", name: "fixture", reasoning: false, input: ["text"],
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: 98304, maxTokens: 8192 }],
  } } }))
  writeFileSync(join(agent, "settings.json"), '{"retry":{"enabled":false}}')
  const env = { PATH: process.env.PATH, HOME: root, PI_CODING_AGENT_DIR: agent, TMPDIR: root,
    XDG_STATE_HOME: join(root, "state"), XDG_CONFIG_HOME: join(root, "config"), LANG: "C.UTF-8" }
  const running = promisify(execFile)("pi", ["--print", "--no-session", "--approve", "--offline",
    "--no-skills", "--no-mcp", "--no-extensions", "--no-prompt-templates", "--extension", adapter,
    "--provider", "fixture", "--model", "fixture", "--tools", "spec_slices_assess",
    "Use Spec Slices para avaliar se a especificação cabe no contexto."],
  { cwd: root, env, timeout: 30000 })
  running.child.stdin.end()
  const result = await running.catch(error => { throw failure ?? error })
  if (failure) throw failure
  assert.equal(requests, 2)
  assert.equal(result.stdout.trim(), report.message)
  assert.equal(readFileSync(spec, "utf8"), original)
  assert.equal(existsSync(join(root, ".specify/.spec-slices")), false)
  console.log("Pi", report.message)
} finally {
  server.closeAllConnections()
  await new Promise(resolve => server.close(resolve))
  rmSync(root, { recursive: true, force: true })
}
