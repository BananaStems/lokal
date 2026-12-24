/** @jsxImportSource @opentui/solid */
// Lokal's part of the OpenCode screen: the way back to the launcher, the Tor and ngrok switches, and the sidebar's worm, goal, context and status.
// Runs inside the agent's sandbox. Run tests/opencode-panels.test.py after an OpenCode update.
import { Plugin } from "@opencode/plugin/tui"
import { useTerminalDimensions } from "@opentui/solid"
import { readFileSync, writeFileSync } from "node:fs"
import { createMemo, createSignal, For, onCleanup, Show } from "solid-js"
import { frame } from "./worm"

// Set by agent.sh. Do not ask port 9050 instead: Tor answers there in open mode too.
const on = { Tor: !!process.env.ALL_PROXY, ngrok: !!process.env.NGROK_AUTHTOKEN }, perf = process.env.AGENT_PERF === "1"
// Where a switch is asked for; the launcher reads it once OpenCode has closed. Unset in a window too small for the launcher: no switches.
const REQUEST = process.env.LOKAL_SWITCH, to = (name) => (on[name] ? "off" : "on")
const MODEL = "http://127.0.0.1:8080"
// The launcher's colours (scripts/dash/ui.py). The panels paint their own black, so a light theme reads the same.
const G = { bk: "#000000", dim: "#005f00", frame: "#008700", lo: "#00af5f", mid: "#00d75f", hi: "#87ff87", amber: "#ffaf00" }
const PIXEL = { " ": G.bk, k: G.bk, d: G.frame, m: G.mid, l: G.hi }
const NO_GOAL = "None yet. Tell the AI your goal and ask it to save it."

const sh = (...cmd) => new Response(Bun.spawn(cmd, { stderr: "ignore" }).stdout).text()
const get = (path) => fetch(MODEL + path, { signal: AbortSignal.timeout(2500) }).then((r) => r.text())

/** Memory as scripts/dash/status.py counts it. */
async function memory() {
  const [vm, size] = await Promise.all([sh("vm_stat"), sh("sysctl", "-n", "hw.memsize")])
  const n = (k) => Number(vm.match(new RegExp(k + ":?\\s+(\\d+)"))?.[1] ?? 0)
  const used = (n("Pages active") + n("Pages wired down") + n("Pages occupied by compressor")) * n("page size of")
  return [used, Number(size)].map((b) => Math.round(b / 2 ** 30))
}

/** Text under "## Goal" in the project's brain. */
async function readGoal() {
  const md = await Bun.file(process.cwd() + "/brain/INDEX.md").text().catch(() => "")
  const part = `\n${md}`.split("\n## Goal")[1]?.split("\n## ")[0] ?? ""
  return part.split("\n").map((l) => l.replace(/^\s*- |\p{Cc}/gu, "").trim()).filter(Boolean).join("\n")
}

/** The first sentence, at most 100 characters: the sidebar's goal. The pop-up shows all of it. */
function short(text) {
  const [first] = new Intl.Segmenter("en", { granularity: "sentence" }).segment(text), s = first?.segment.trim() ?? ""
  return s.length > 100 ? s.slice(0, 99).replace(/\s+\S*$/, "") + "…" : s
}

export default Plugin.define({
  id: "lokal.status",
  setup(ctx) {
    const [mem, setMem] = createSignal(), [up, setUp] = createSignal(), [tps, setTps] = createSignal(0), [goal, setGoal] = createSignal("")
    const poll = () => {
      memory().then(setMem).catch(() => {})
      readGoal().then(setGoal).catch(() => {})
      // /health answers at once even while the model reads a long chat; /metrics may not, so it only gives the speed.
      get("/health").then((t) => setUp(t.includes('"ok"')), () => setUp(false))
      get("/metrics").then((t) => setTps(Math.round(Number(t.match(/^llamacpp:predicted_tokens_seconds\s+(\S+)/m)?.[1] ?? 0)))).catch(() => {})
    }
    poll()
    const timer = setInterval(poll, 3000)
    onCleanup(() => clearInterval(timer))

    /** After a switch: a half-typed message goes back from OpenCode's own stash into the message box. */
    const unstash = () => {
      try {
        const last = JSON.parse(readFileSync(`${process.env.XDG_STATE_HOME}/opencode/prompt-stash.jsonl`, "utf8").trim().split("\n").at(-1))
        // shortcut: fresh means ours, an older one was stashed by hand; if that goes wrong, pass the launcher a mark. The wait: the box must be drawn.
        if (chat && Date.now() - last.timestamp < 600_000) setTimeout(() => ctx.keymap.dispatch("prompt.stash.pop"), 500)
      } catch {} // nothing stashed
    }
    // From the launcher: go on with the last chat, or after a switch with the one that was open ("new": the start screen).
    // OpenCode's own --continue shows an error in a project with none.
    const chat = process.env.LOKAL_CHAT
    if (process.env.LOKAL_UI === "1" && chat !== "new")
      (chat ? ctx.client.session.get({ sessionID: chat }) : ctx.client.session.list({ limit: 1, order: "desc", parentID: null, archived: false, directory: process.cwd() }).then((r) => r.data[0]))
        .then((s) => { if (s) ctx.ui.router.navigate({ type: "session", sessionID: s.id }) }).catch(() => {}).then(unstash)
    else unstash()

    // The buttons themselves carry the warning: OpenCode's pop-up message would cover the sidebar's.
    const [asked, setAsked] = createSignal("")
    let forget
    /** what: "projects", or the switch to turn ("Tor", "ngrok"). A warning counts for what was pressed only. */
    const leave = (what) => {
      const busy = ctx.data.session.list().some((s) => ctx.data.session.status(s.id) === "running")
      if (busy && asked() !== what) {
        clearTimeout(forget)
        forget = setTimeout(() => setAsked(""), 5000)
        return setAsked(what)
      }
      if (what !== "projects") {
        const at = ctx.ui.router.current()
        try { writeFileSync(REQUEST, `${what.toLowerCase()} ${to(what)} ${at.type === "session" ? at.sessionID : "new"}`) }
        catch (e) { return ctx.ui.toast.show({ variant: "error", title: `${what} was not switched`, message: String(e?.message ?? e) }) }
        ctx.keymap.dispatch("prompt.stash") // a half-typed message; does nothing when the box is empty
      }
      ctx.keymap.dispatch("app.exit")
    }

    const mode = (id) => {
      if (ctx.data.session.status(id) !== "running") return "idle"
      const part = ctx.data.session.message.list(id).findLast((m) => m.type === "assistant" && !m.time.completed)?.content.at(-1)
      return part && part.type !== "reasoning" ? "doing" : "thinking" // a tool or the answer; else reading and reasoning
    }

    /** Two pixel rows as one line of underlined lower half blocks (as pixels() in ui.py), equal neighbours joined. */
    const cells = (hi, lo) => [...hi].reduce((out, c, i) => {
      const last = out.at(-1), bg = PIXEL[c], fg = PIXEL[lo[i]]
      if (c === "z") out.push({ bg: G.bk, fg: G.lo, text: "z" })
      else if (last && last.text !== "z" && last.bg === bg && last.fg === fg) last.text += "▄"
      else out.push({ bg, fg, text: "▄", underline: true })
      return out
    }, [])

    const Panel = (p) => <box border borderStyle="double" borderColor={G.frame} title={` ${p.title} `} titleColor={G.hi} paddingLeft={p.pad ?? 1}
      bottomTitle={p.more} bottomTitleAlignment="right" onMouseUp={p.onClick}>{p.children}</box>
    const Row = (p) => <box flexDirection="row"><text width={13} fg={G.lo}>{p.name}</text><text wrapMode="none" fg={p.fg ?? G.hi}>{p.value}</text></box>
    const Switch = (p) => <Row name={p.name} value={p.on ? "ON" : "OFF"} fg={p.on ? G.hi : G.lo} />
    /** A switch with its button. The warning is as long as the panel is wide: 13 + 4 + 17. */
    const Turn = (p) => <box flexDirection="row"><box width={17}><Switch name={p.name} on={on[p.name]} /></box>
      <Show when={REQUEST}><text wrapMode="none" fg={asked() === p.name ? G.amber : G.mid} onMouseUp={() => leave(p.name)}>{asked() === p.name ? "[stop the reply?]" : `[turn ${to(p.name)}]`}</text></Show></box>

    const Worm = (p) => {
      const [t, setT] = createSignal(0)
      let next
      const step = () => { setT((n) => n + 1); next = setTimeout(step, mode(p.id) === "idle" ? 700 : 130) }
      next = setTimeout(step, 130)
      onCleanup(() => clearTimeout(next)) // so it costs nothing while the sidebar is hidden
      const lines = () => { const f = frame(mode(p.id), t()); return [0, 2, 4].map((y) => cells(f[y], f[y + 1])) }
      return <Panel title={mode(p.id).toUpperCase()} pad={0}>
        <For each={lines()}>{(l) => <text wrapMode="none"><For each={l}>{(c) => <span style={c}>{c.text}</span>}</For></text>}</For>
      </Panel>
    }

    /** The chat's size, counted as OpenCode does: its last reply since the latest summary, and none that was undone. */
    const used = (id) => {
      const chat = ctx.data.session.get(id), all = ctx.data.session.message.list(id), undone = all.findIndex((m) => m.id === chat?.revert?.messageID)
      const now = undone < 0 ? all : all.slice(0, undone), m = now.findLast((m) => (m.type === "assistant" && m.tokens) || (m.type === "compaction" && m.status === "completed"))
      const max = ctx.data.location.model.list(chat?.location)?.find((x) => x.providerID === m?.model?.providerID && x.id === m.model.id)?.limit.context
      if (m?.type !== "assistant" || !max) return
      const t = m.tokens, n = t.input + t.output + t.reasoning + t.cache.read + t.cache.write
      if (n > 0) return { n, max, percent: Math.round((n / max) * 100) }
    }
    const Context = (p) => {
      const now = createMemo(() => used(p.id))
      return <Panel title="CONTEXT">
        <box height={1} marginRight={1} backgroundColor={G.dim}><box height={1} width={`${Math.min(100, now()?.percent ?? 0)}%`} backgroundColor={G.mid} /></box>
        <text wrapMode="none" fg={now() ? G.hi : G.lo}>{now() ? `${now().n.toLocaleString("en")} of ${now().max.toLocaleString("en")} tokens (${now().percent}%)` : "Counted after the next reply"}</text>
      </Panel>
    }

    /** Behind a click on the goal: all of it, and the chat's latest summary. In OpenCode's own colours, as it is there to be read. */
    const Summary = (p) => {
      const size = useTerminalDimensions(), c = ctx.theme.text
      const when = p.last ? `, ${new Date(p.last.time.created).toLocaleString("en-AU", { dateStyle: "short", timeStyle: "short" })}` : ""
      const lines = () => `${goal() || NO_GOAL}\n\n# Latest summary of this chat${when}\n\n${p.last?.summary.trim() ?? "None yet. One is written when the context is nearly full, or with /compact."}`.split("\n")
      return <box paddingLeft={3} paddingRight={3} paddingBottom={1} gap={1}>
        <box flexDirection="row" justifyContent="space-between"><text fg={c.base}><b>Goal and summary</b></text><text fg={c.muted}>{"↑↓ scroll   esc close"}</text></box>
        <scrollbox focused maxHeight={Math.max(8, Math.floor(size().height * 0.6))} contentOptions={{ minHeight: 0 }} scrollbarOptions={{ visible: false }}>
          <For each={lines()}>{(l) => <text wrapMode="word" fg={c.base}>{/^#+ /.test(l) ? <b>{l.replace(/^#+ /, "")}</b> : l || " "}</text>}</For>
        </scrollbox>
      </box>
    }
    // Asked of the server: the screen holds only the newest messages of a long chat.
    const openSummary = (sessionID) => ctx.client.message.list({ sessionID, type: "compaction", order: "desc", limit: 20 }).then((r) => {
      const last = r.data.find((m) => m.status === "completed" && m.summary.trim())
      ctx.ui.dialog.show(() => <Summary last={last} />)
      ctx.ui.dialog.set({ size: "large", centered: true })
    }).catch((e) => ctx.ui.toast.show({ variant: "error", title: "The summary did not load", message: String(e?.message ?? e) }))

    ctx.ui.slot({ append: "sidebar.content", render: (at) => <box backgroundColor={G.bk}>
      <box backgroundColor={asked() === "projects" ? G.amber : G.mid} onMouseUp={() => leave("projects")}><text wrapMode="none" fg={G.bk}><b>{asked() === "projects" ? " ◄ STOP THE REPLY? PRESS AGAIN" : " ◄ PROJECTS"}</b></text></box>
      <Worm id={at.sessionID} />
      <Panel title="GOAL" more=" ► SUMMARY " onClick={() => openSummary(at.sessionID)}><text wrapMode="word" fg={goal() ? G.hi : G.lo}>{short(goal()) || NO_GOAL}</text></Panel>
      <Context id={at.sessionID} />
      <Panel title="STATUS">
        <Turn name="Tor" />
        <Turn name="ngrok" />
        <Switch name="Performance" on={perf} />
        <Row name="Memory" value={mem() ? `${mem()[0]} of ${mem()[1]} GB` : "-"} />
        <Row name="AI model" value={up() === undefined ? "○ checking" : !up() ? "○ not answering" : tps() ? `● ${tps()} tok/s` : "● ready"} fg={up() === false ? G.amber : G.hi} />
      </Panel>
    </box> })

    // Under the message box, at every window size, in OpenCode's own colours.
    ctx.ui.slot({ append: "prompt.footer.status", render: () => <box flexDirection="row" gap={2} flexShrink={0}>
      <text wrapMode="none" fg={asked() ? ctx.theme.text.feedback.warning.base : ctx.theme.text.base} onMouseUp={() => leave("projects")}>{!asked() ? "◄ projects" : `◄ stop the reply? again ${asked() === "projects" ? "to leave" : `for ${asked()}`}`}</text>
      <Show when={mem() && !asked()}><text wrapMode="none" fg={ctx.theme.text.muted}>{`${on.Tor ? "Tor  " : ""}${perf ? "Perf  " : ""}${mem()[0]}/${mem()[1]} GB`}</text></Show>
    </box> })

    ctx.ui.slot({ append: "app", render: () => {
      ctx.keymap.layer(() => ({ mode: "global", commands: [{ id: "lokal.projects", title: "Switch project", description: "Close this project and pick another",
        group: "Lokal", palette: true, bind: "<leader>p", slash: { name: "projects" }, run: () => leave("projects") },
        // For windows without the sidebar.
        ...(REQUEST ? Object.keys(on) : []).map((name) => ({ id: `lokal.${name.toLowerCase()}`, title: `Turn ${name} ${to(name)}`, description: `Reopen the chat with ${name} ${to(name)}`,
          group: "Lokal", palette: true, slash: { name: name.toLowerCase() }, run: () => leave(name) }))] }))
      return null
    } })
  },
})
