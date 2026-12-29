// Run with node --test tests/recovery-page.test.cjs from backend. All HTTP is simulated.
const { test } = require("node:test")
const assert = require("node:assert/strict")
const { readFileSync } = require("node:fs")
const { join } = require("node:path")
const { runInNewContext } = require("node:vm")

const script = readFileSync(join(__dirname, "../app/auth/recovery/reset.js"), "utf8")
  .replaceAll("__ORIGIN__", "https://fixture.invalid")
  .replaceAll("__KEY__", "sb_publishable_fixture")

async function loadCallback(type, errors = {}) {
  const calls = []
  let cleared = false
  const form = () => ({
    hidden: true,
    addEventListener(name, action) { this[name] = () => action({preventDefault() {}}) },
    reset() { this.wasReset = true }
  })
  const fields = {
    request: form(), email: {...form(), value: " student@example.com "}, send: {},
    "request-issue": {},
    reset: form(), status: {}, title: {}, first: {value: "synthetic-input-only"},
    repeat: {value: "mismatch"}, submit: {}, issue: {}
  }
  await runInNewContext(script, {
    location: {hash: type ? "#type=" + type + "&access_token=synthetic" : ""},
    history: {replaceState: (_, title, path) => { cleared = path === "/" }},
    document: {getElementById: id => fields[id]},
    URLSearchParams, AbortSignal,
    fetch: async (url, options) => {
      assert.ok(cleared && url.startsWith("https://fixture.invalid/auth/v1/"))
      assert.equal(options.redirect, "error")
      assert.equal(options.credentials, "omit")
      const call = options.method + " " + url.split("/auth/v1")[1]
      if (call === "POST /recover") {
        assert.equal(options.headers.Authorization, undefined)
        assert.deepEqual(JSON.parse(options.body), {email: "student@example.com"})
      }
      calls.push(call)
      if (errors[call] instanceof Error) throw errors[call]
      if (errors[call]) return {ok: false, status: errors[call]}
      return {
        ok: true, status: url.includes("logout") ? 204 : 200,
        json: async () => url.includes("/token")
          ? {access_token: "synthetic-login", user: {id: "fixture"}}
          : {id: "fixture", email: "student@example.com"}
      }
    }
  })
  assert.ok(cleared)
  return {calls, fields, submit: () => fields.reset.submit()}
}

test("rejects a signup fragment without calling Auth", async () => {
  const {calls, fields} = await loadCallback("signup")
  assert.equal(fields.reset.hidden, true)
  assert.equal(fields.request.hidden, false)
  assert.deepEqual(calls, [])
})

test("a plain visit offers email entry and sends once only after submission", async () => {
  const {calls, fields} = await loadCallback()
  assert.equal(fields.reset.hidden, true)
  assert.equal(fields.request.hidden, false)
  assert.deepEqual(calls, [])
  const pending = fields.request.submit()
  assert.equal(fields.send.textContent, "Sending…")
  assert.equal(fields.email.readOnly, true)
  await Promise.all([pending, fields.request.submit()])
  assert.deepEqual(calls, ["POST /recover"])
  assert.equal(fields.request.wasReset, true)
  assert.equal(fields.request.hidden, true)
  assert.equal(fields.title.textContent, "Check your email")
})

test("invalid recovery sessions offer a new link without forwarding the bearer", async () => {
  const {calls, fields} = await loadCallback("recovery", {"GET /user": 401})
  assert.equal(fields.reset.hidden, true)
  assert.equal(fields.request.hidden, false)
  await fields.request.submit()
  assert.deepEqual(calls, ["GET /user", "POST /recover"])
})

test("a rate limit allows manual retry without sending another request", async () => {
  const {calls, fields} = await loadCallback("", {"POST /recover": 429})
  await fields.request.submit()
  assert.equal(fields.send.disabled, false)
  assert.equal(fields.request.hidden, false)
  assert.equal(fields.email.readOnly, false)
  assert.match(fields["request-issue"].textContent, /Email limit reached \(429\)/)
  assert.equal(fields.send.textContent, "Try again")
  assert.deepEqual(calls, ["POST /recover"])
})

test("invalid addresses show an inline warning until edited", async () => {
  const {calls, fields} = await loadCallback()
  fields.email.invalid()
  assert.match(fields["request-issue"].textContent, /valid email/)
  fields.email.input()
  assert.equal(fields["request-issue"].textContent, "")
  assert.deepEqual(calls, [])
})

test("a rejected request shows the HTTP status without exposing provider data", async () => {
  const {fields} = await loadCallback("", {"POST /recover": 503})
  await fields.request.submit()
  assert.match(fields["request-issue"].textContent, /HTTP 503/)
  assert.equal(fields.send.disabled, false)
})

test("timeout and connection failures stay distinct and never display raw errors", async () => {
  for (const [error, hint] of [
    [new DOMException("private", "TimeoutError"), /timed out/],
    [new TypeError("private"), /Connection failed/]
  ]) {
    const {fields, calls} = await loadCallback("", {"POST /recover": error})
    await fields.request.submit()
    assert.match(fields["request-issue"].textContent, hint)
    assert.doesNotMatch(fields["request-issue"].textContent, /private/)
    assert.equal(fields.send.disabled, false)
    assert.equal(fields.email.readOnly, false)
    assert.deepEqual(calls, ["POST /recover"])
  }
})

test("session expiry during update clears the password fields and offers a new link", async () => {
  const {calls, fields, submit} = await loadCallback("recovery", {"PUT /user": 401})
  fields.repeat.value = fields.first.value
  await submit()
  assert.equal(fields.reset.wasReset, true)
  assert.equal(fields.reset.hidden, true)
  assert.equal(fields.request.hidden, false)
  assert.deepEqual(calls, ["GET /user", "PUT /user"])
})

test("checks the account, rejects a mismatch, updates and verifies the new login", async () => {
  const {calls, fields, submit} = await loadCallback("recovery")
  assert.equal(fields.reset.hidden, false)
  assert.equal(fields.request.hidden, true)
  await submit()
  assert.deepEqual(calls, ["GET /user"])
  fields.repeat.value = fields.first.value
  await submit()
  assert.deepEqual(calls, [
    "GET /user", "PUT /user", "POST /logout?scope=global",
    "POST /token?grant_type=password", "POST /logout?scope=local"
  ])
  assert.match(fields.status.textContent, /New login verified/)
})
