import assert from "node:assert/strict"
import test from "node:test"
import install from "../pi/spec-slices.ts"

function adapter() {
  const hooks = {}
  install({ on(name, handler) { hooks[name] = handler } })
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
