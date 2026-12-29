// Development only. The fragment is processed here and never posted to localhost.
(async () => {
  "use strict"
  const byId = id => document.getElementById(id)
  const form = byId("reset")
  const status = byId("status")
  const fragment = new URLSearchParams(location.hash.slice(1))
  history.replaceState(null, "", "/")
  const access = fragment.get("access_token")

  async function auth(path, method, token, payload) {
    const headers = {apikey: "__KEY__", "Content-Type": "application/json"}
    if (token) headers.Authorization = "Bearer " + token
    const response = await fetch("__ORIGIN__/auth/v1" + path, {
      method, headers, body: JSON.stringify(payload), credentials: "omit",
      redirect: "error", cache: "no-store", referrerPolicy: "no-referrer",
      signal: AbortSignal.timeout(12000)
    })
    if (!response.ok) throw new Error(String(response.status))
    if (response.status !== 204 && path !== "/recover") return response.json()
  }

  function offerLink(message) {
    const request = byId("request")
    const send = byId("send")
    const email = byId("email")
    const issue = byId("request-issue")
    status.textContent = message
    email.addEventListener("invalid", () => {
      issue.textContent = "Enter a valid email address for your test account."
    })
    email.addEventListener("input", () => { issue.textContent = "" })
    request.addEventListener("submit", async event => {
      event.preventDefault()
      if (send.disabled) return
      issue.textContent = ""
      email.readOnly = true
      send.disabled = true
      send.textContent = "Sending…"
      status.textContent = "Requesting a new link…"
      try {
        await auth("/recover", "POST", null, {email: email.value.trim()})
        request.reset()
        request.hidden = true
        byId("title").textContent = "Check your email"
        status.textContent = "If this email is registered, open the newest reset link once on this computer. Enter your new password in the tab that opens. Do not refresh it."
      } catch (error) {
        status.textContent = "We couldn’t confirm the reset email."
        if (error.message === "429") {
          issue.textContent = "Email limit reached (429). Wait before trying again. This may take up to an hour."
        } else if (error.name === "TimeoutError") {
          issue.textContent = "Request timed out. Check your inbox before trying again."
        } else if (/^[45][0-9]{2}$/.test(error.message)) {
          issue.textContent = "Supabase returned HTTP " + error.message + ". Check your email address and try later."
        } else {
          issue.textContent = "Connection failed. Check your internet connection and inbox before trying again."
        }
        email.readOnly = false
        send.textContent = "Try again"
        send.disabled = false
      }
    })
    request.hidden = false
  }

  if (!access || fragment.get("type") !== "recovery" || fragment.has("error")) {
    offerLink(fragment.toString()
      ? "This link cannot reset your password. Request a new link below."
      : "Enter your email to get a reset link. The link opens the new password form.")
    return
  }

  let account
  try {
    account = await auth("/user", "GET", access)
    if (!account.id || !account.email) throw new Error("401")
  } catch {
    offerLink("Could not verify this recovery session. Check your connection and request a new link.")
    return
  }
  status.textContent = "Set a new password for " + account.email + " without refreshing this tab. We’ll sign out existing sessions and test the new login once."
  form.addEventListener("submit", async event => {
    event.preventDefault()
    const submit = byId("submit")
    if (submit.disabled) return
    const password = byId("first").value
    const issue = byId("issue")
    if (password !== byId("repeat").value || password.length < 12 || password.length > 256) {
      issue.textContent = "Enter the same 12–256 character password in both fields."
      return
    }
    issue.textContent = ""
    submit.disabled = true
    submit.textContent = "Updating…"
    try {
      await auth("/user", "PUT", access, {password})
    } catch (error) {
      if (error.message === "401" || error.message === "403") {
        form.reset()
        form.hidden = true
        offerLink("This session can no longer update your password. Request a new link.")
        return
      }
      issue.textContent = error.message === "422" ? "Choose a different, stronger password."
        : "Update could not be confirmed. Check your connection and session."
      submit.textContent = "Update password"
      submit.disabled = false
      return
    }
    form.reset()
    form.hidden = true
    byId("title").textContent = "Password updated"
    status.textContent = "Verifying your new login…"
    try {
      await auth("/logout?scope=global", "POST", access)
      const session = await auth("/token?grant_type=password", "POST", null, {
        email: account.email, password
      })
      if (!session.access_token || session.user?.id !== account.id) throw new Error("401")
      await auth("/logout?scope=local", "POST", session.access_token)
      status.textContent = "New login verified. You’re signed out and can close this tab."
    } catch {
      status.textContent = "Your password changed. Login or sign-out still needs verification. Run TestLogin in PowerShell."
    }
  })
  form.hidden = false
})()
