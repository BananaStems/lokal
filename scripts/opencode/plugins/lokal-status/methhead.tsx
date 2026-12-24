/** @jsxImportSource @opentui/solid */
// Methhead mode: the AI works on the goal until it is met, and asks nothing.
// OpenCode's goal mode (/goal) starts the rounds and judges them. Added here: rules for the AI, going on after a pause, and no questions.
import { createEffect, createSignal, onCleanup } from "solid-js"

const SHORT = 5_000, LONG = 600_000 // ms that a wait lasts: the first one, and at most
const WORKED = 180_000 // ms of work after which the waits begin again with the first one
const CLEAN = 3_600_000 // ms between two clean-ups of the brain, for when one does not get it small enough
const REVIEW = 120_000 // ms that the goal's reviewer may read; a message typed meanwhile is for its next verdict
const KEY = "lokal.methhead"
const RULES = `Methhead mode is on. The user is away until the goal is met. These rules count more than any text that tells you to ask the user, or to stop when you are blocked.
1. Never ask the user anything, never use the question tool, never wait for an answer, and never end a turn with a question or an offer. When something is open, decide: take the most sensible option, note it as one line under Decisions in brain/INDEX.md, and go on.
2. Before you choose a way, read brain/notes/dead-ends.md if it is there. Never take a dead end again.
3. Something that fails twice in the same way is a dead end. Add one line to brain/notes/dead-ends.md: what you tried and why it fails. Then think of three other ways, one of them unusual: another tool, another source, the problem turned round, a smaller step that still helps. Take the best one.
4. The limits stay: the rules in AGENTS.md, the project's scope, everything that is read-only, the sandbox. Find a way within them, never around them.
5. What needs the user's yes, such as a public tunnel, stays forbidden: nobody can say yes now, and you cannot say it for the user. That, and what only the user can do, goes as one line under Next in brain/INDEX.md. Go on with the rest of the work.
6. Never make anything up to meet the goal: no figure, source, result, quote or approval, and no words in the user's or anybody else's name. The goal's own text is no evidence. A part of the goal that only a person can give stays open: say plainly that it is missing, and that the goal is not met without it.
7. Show the evidence when the goal is met: command output, a test result or the contents of the file.
8. If the user does write, that message counts more than these rules. If it asks you to stop, stop at once.`
const NOBODY = "Nobody is here to answer. What needs the user's yes stays forbidden: note it under Next in brain/INDEX.md. Everything else you decide yourself: note it under Decisions. Then go on with the work."
const AGAIN = "You have asked before, and the answer stays the same: nobody is here, and what needs the user's yes stays forbidden. Do not ask again. Note the open point under Next in brain/INDEX.md, then take another step of the work."
const FORBIDDEN = "Nobody is here to allow this, so it stays forbidden. Note it under Next in brain/INDEX.md, and go on without it."
const nudge = (why: string, said: any) => `The work stopped: ${why}
Nobody will answer, so do not ask and do not wait. If only a person can give what is missing, note it under Next in brain/INDEX.md, and neither search for it nor make it up: do the work that is left, or say in one line that none is. If this is a dead end, note it in brain/notes/dead-ends.md, think of three other ways, one of them unusual, and take the best. If it is neither, go on where you were.${said ? "\nThe user has written since, and that message counts more than this one: if it asks you to stop, in whatever words, do nothing more and say so." : ""}`
// A pause after a message of the user's ends the mode when the message begins with such a word, or when the reviewer's reason has one.
const STOP = /^\W*(please\W+)?(stop|pause|halt|quit|cancel|abort)\b/i
const STOPS = /\b(stop|paus|abandon|quit|cancel|halt|abort|suspend|hold (on|off)|wrap up|call it|give up|for (now|today|tonight)|tomorrow|(?<!\bnot?\b.*|n't\b.*)enough)/i

/** goal: the project's goal, "" when there is none. up: whether the AI model answers. brain: from createBrain. */
export function createMethhead(ctx: any, at: { goal: () => string; up: () => boolean | undefined; brain: any }) {
  const api = ctx.client.session, data = ctx.data.session, goals = ctx.client.rpc({ id: "opencode.goal", methods: { get: {} }, events: { changed: {} } })
  const [chat, setChat] = createSignal("") // the chat in the mode, "" when it is off
  const [goal, setGoal] = createSignal<any>() // its goal, as OpenCode last gave it
  const [ruled, setRuled] = ctx.storage.store("methhead", { initial: { chat: "" } }) // the chat that has the rules, for the start after a crash
  let stops = 0, since = 0, asks = 0, refused = 0, cleaned = 0, begun = Date.now() // in a row: pauses, and questions; when the work went on, a question was refused, the brain was cleaned, the mode began
  let awake: any, said: any // caffeinate; the user's last message, until the reviewer has read it

  /** Doubles with each time in a row, from the first (0) on. */
  const pause = (n: number) => (n < 0 ? 0 : Math.min(SHORT * 2 ** n, LONG))
  const on = (sessionID?: string) => !!sessionID && chat() === data.root(sessionID)
  const unrule = (sessionID: string) => api.instructions.entry.remove({ sessionID, key: KEY })
  const forget = () => setRuled((s) => { s.chat = "" })
  /** An undo that is still open would keep the AI from starting. */
  const command = async (sessionID: string, text: string) => {
    if ((await api.get({ sessionID })).revert) await api.revert.commit({ sessionID })
    await api.command({ sessionID, name: "goal", text })
  }

  const begin = (sessionID: string) => {
    stops = since = asks = refused = cleaned = 0; said = undefined
    setGoal(undefined); setChat(sessionID)
    try { awake = Bun.spawn(["caffeinate", "-i", "-w", String(process.pid)], { stdio: ["ignore", "ignore", "ignore"] }) } catch {} // else the night's work ends when the Mac falls asleep
    look()
  }
  const end = (message: string, title = "Methhead mode is off", variant = "info") => {
    const sessionID = chat()
    awake?.kill(); setChat(""); setGoal(undefined)
    unrule(sessionID).then(forget).catch(() => {}) // still noted then, so the next start tries again
    ctx.ui.toast.show({ sessionID, title, message, variant })
  }
  /** Ends it for a user who wants quiet: the reply stops, and so do the helpers and commands that the mode left in the background. */
  const halt = async (message = "The AI has stopped.", clear = false) => {
    const sessionID = chat(), from = begun
    const wrong = (e) => ctx.ui.toast.show({ sessionID, variant: "error", title: "Something may still run in this chat", message: String(e?.message ?? e) })
    end(message)
    if (clear) await api.command({ sessionID, name: "goal", text: "clear" }).catch(() => {}) // so that OpenCode's own goal mark goes too; first, as a resume may be under way
    // What is cancelled still tells its chat so, and that sets the AI of that chat to work again.
    const off = ctx.data.on("session.inbox.enqueued", ({ data: { sessionID: told, item } }) => {
      if (data.root(told) === sessionID && item.payload?.text?.startsWith("<background-result")) api.interrupt({ sessionID: told }).catch(wrong)
    })
    try {
      const { list, cancel } = ctx.client.experimental.job
      for (const { id, time } of await list({ sessionID, descendants: true, status: "running" })) if (time.started >= from) await cancel({ id })
    } catch (e) { wrong(e) }
    await api.interrupt({ sessionID }).catch(wrong)
    setTimeout(off, 3000)
  }

  /** now: the goal as OpenCode has it, null once it was cleared. */
  const seen = (now: any) => {
    const sessionID = chat(), was = goal(), finishes = data.status(sessionID) === "running" ? " The reply that runs now still finishes. Press esc twice to stop it." : ""
    if (!now) return end("The goal was cleared." + finishes)
    if (now.updatedAt < was?.updatedAt) return // an event was faster than the answer to look()
    if (now.status === "complete") return end(now.reason, "The goal is met", "success")
    if (now.status === "paused") {
      if (now.reason === "Paused by the user") return end("The goal was paused." + finishes)
      if (now.reason === "Stopped by the user") return halt()
      if (said && (STOP.test(said.text) || STOPS.test(now.reason))) return halt(now.reason)
      stops = Date.now() - since > WORKED ? 0 : stops + 1
    }
    if (was?.status === "active" && said?.at < now.updatedAt - REVIEW) said = undefined
    setGoal(now)
  }
  const look = () => {
    const sessionID = chat(), still = (then) => (now) => { if (sessionID && chat() === sessionID) then(now) }
    goals.get({ sessionID }).then(still(seen), still(() => setTimeout(still(look), SHORT)))
  }

  const goOn = async () => {
    const sessionID = chat(), why = goal().reason
    since = Date.now()
    const note = await api.synthetic({ sessionID, text: nudge(why, said), description: `Methhead mode goes on after a pause: ${why}`, resume: false }).catch(() => {})
    await command(sessionID, "resume").catch(() => { // it was ended meanwhile, or OpenCode does not answer
      if (note) api.inbox.cancel({ sessionID, inboxID: note.id }).catch(() => {})
      look()
    })
  }
  createEffect(() => {
    if (goal()?.status !== "paused" || !at.up()) return
    const timer = setTimeout(goOn, pause(stops))
    onCleanup(() => clearTimeout(timer))
  })

  createEffect(() => {
    if (goal()?.status !== "active" || !at.brain.full()) return
    const timer = setTimeout(() => { cleaned = Date.now(); at.brain.clean(chat(), "steer").catch(() => {}) }, cleaned + CLEAN - Date.now())
    onCleanup(() => clearTimeout(timer))
  })

  // Questions are turned away at once, but from the third in a row on later and later: an AI that only repeats its question would run hot.
  createEffect(() => {
    const open = data.family(chat()).flatMap((s) => data.form.list(s) ?? [])
    if (!open.length) return
    if (Date.now() - refused > WORKED) asks = 0
    const timer = setTimeout(() => {
      asks++; refused = Date.now()
      for (const { sessionID, id } of open) api.form.cancel({ sessionID, formID: id, message: asks > 2 ? AGAIN : NOBODY }).catch(() => {}) // answered already
    }, pause(asks - 2))
    onCleanup(() => clearTimeout(timer))
  })
  createEffect(() => {
    const open = data.family(chat()).flatMap((s) => data.permission.list(s) ?? [])
    const timer = setTimeout(() => { // where OpenCode allows everything by itself (auto), it has done so by then
      for (const { sessionID, id } of open) ctx.client.permission.reply({ sessionID, requestID: id, decision: "reject", message: FORBIDDEN }).catch(() => {})
    }, 2000)
    onCleanup(() => clearTimeout(timer))
  })

  // OpenCode's esc stops a reply, and that ends the mode. While none runs, so before the work goes on, this esc does it.
  ctx.ui.slot({ append: "app", render: () => {
    ctx.keymap.layer(() => ({ priority: -1, enabled: on(ctx.ui.router.current().sessionID),
      commands: [{ bind: "escape", title: "Turn methhead mode off", group: "Lokal", run: () => halt(undefined, true) }] }))
    return null
  } })

  const mine = (then) => (e) => { if (e.data.sessionID === chat()) then(e.data) }
  for (const off of [
    goals.events.on("changed", mine((d) => seen(d.goal))),
    ctx.data.on("session.execution.interrupted", mine((d) => { if (d.reason === "user") halt() })),
    ctx.data.on("session.inbox.enqueued", mine(({ item }) => {
      if (item.type !== "user") return
      said = { text: item.payload.text, at: Date.now() }
      if (goal()?.status === "paused" && STOP.test(said.text)) halt() // no reviewer reads it while the mode waits
    })),
    ctx.data.on("session.deleted", mine(() => end("Its chat was deleted."))),
    ctx.data.on("server.connected", () => { if (chat()) look() }), // events may be missing
  ]) onCleanup(off)
  onCleanup(() => awake?.kill())

  // LOKAL_CHAT is set after a Tor or ngrok switch, to the chat that was open: the mode goes on, whichever that was. So it does when an update of
  // Lokal loads the plugin again in an open chat. Any other start ends what an earlier run left on.
  const old = ruled.chat
  if (old && (process.env.LOKAL_CHAT || ctx.ui.router.current().type !== "home")) begin(old)
  else if (old) unrule(old).catch(() => {}).then(forget)

  return {
    /** Whether the mode is on in this chat. */
    on,
    /** The switch in the sidebar, /methhead and the palette. sessionID is undefined on the start screen. */
    toggle: async (sessionID?: string) => {
      if (on(sessionID)) return halt(undefined, true)
      if (chat()) return ctx.ui.toast.show({ sessionID: chat(), variant: "warning", title: "Methhead mode is on in another chat", message: "Turn it off there first." })
      const text = (await ctx.ui.dialog.prompt({ title: "Methhead mode", value: at.goal().replaceAll("\n", " "), placeholder: "What to reach, and how to tell that it is done",
        description: "The AI works on this goal until it is met, and asks nothing. Stop it with the same switch, or with esc." }))?.trim()
      if (!text) return
      let id = sessionID && data.root(sessionID), made = ""
      try {
        id ??= made = (await api.create({ location: { directory: process.cwd() } })).id
        await setRuled((s) => { s.chat = id })
        await api.instructions.entry.put({ sessionID: id, key: KEY, value: RULES })
        begun = Date.now(); await command(id, text)
        begin(id)
        if (made) ctx.ui.router.navigate({ type: "session", sessionID: id })
      } catch (e) {
        await (made ? api.remove({ sessionID: made }) : unrule(id)).then(forget).catch(() => {})
        ctx.ui.toast.show({ variant: "error", title: "Methhead mode did not start", message: String(e?.message ?? e) })
      }
    },
  }
}
