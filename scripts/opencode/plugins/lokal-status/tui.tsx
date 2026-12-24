/** @jsxImportSource @opentui/solid */
// Lokal's part of the OpenCode screen: the way back to the launcher, and the sidebar's worm, goal and status.
// Runs inside the agent's sandbox. Run tests/opencode-panels.test.py after an OpenCode update.
import { Plugin } from "@opencode/plugin/tui"
import { createSignal, For, onCleanup, Show } from "solid-js"
import { frame } from "./worm"

// Set by agent.sh. Do not ask port 9050 instead: Tor answers there in open mode too.
const tor = !!process.env.ALL_PROXY, perf = process.env.AGENT_PERF === "1"
const MODEL = "http://127.0.0.1:8080"
// The launcher's colours (scripts/dash/ui.py). The panels paint their own black, so a light theme reads the same.
const G = { bk: "#000000", frame: "#008700", lo: "#00af5f", mid: "#00d75f", hi: "#87ff87", amber: "#ffaf00" }
const PIXEL = { " ": G.bk, k: G.bk, d: G.frame, m: G.mid, l: G.hi }

const sh = (...cmd) => new Response(Bun.spawn(cmd, { stderr: "ignore" }).stdout).text()
const get = (path) => fetch(MODEL + path, { signal: AbortSignal.timeout(2500) }).then((r) => r.text())

/** Memory as scripts/dash/status.py counts it. */
async function memory() {
  const [vm, size] = await Promise.all([sh("vm_stat"), sh("sysctl", "-n", "hw.memsize")])
  const n = (k) => Number(vm.match(new RegExp(k + ":?\\s+(\\d+)"))?.[1] ?? 0)
  const used = (n("Pages active") + n("Pages wired down") + n("Pages occupied by compressor")) * n("page size of")
  return [used, Number(size)].map((b) => Math.round(b / 2 ** 30))
}

/** Text under "## Goal" in the project's brain, on one line. */
async function readGoal() {
  const md = await Bun.file(process.cwd() + "/brain/INDEX.md").text().catch(() => "")
  const part = `\n${md}`.split("\n## Goal")[1]?.split("\n## ")[0] ?? ""
  return part.split("\n").map((l) => l.replace(/^\s*- /, "").trim()).filter(Boolean).join(" ").replace(/\p{Cc}/gu, "").slice(0, 160)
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

    // From the launcher: go on with the last chat. OpenCode's own --continue shows an error in a project with none.
    if (process.env.LOKAL_UI === "1")
      ctx.client.session.list({ limit: 1, order: "desc", parentID: null, archived: false, directory: process.cwd() })
        .then((r) => { const s = r.data[0]; if (s) ctx.ui.router.navigate({ type: "session", sessionID: s.id }) }).catch(() => {})

    // The buttons themselves carry the warning: OpenCode's pop-up message would cover the sidebar's.
    const [asked, setAsked] = createSignal(false)
    const leave = () => {
      const busy = ctx.data.session.list().some((s) => ctx.data.session.status(s.id) === "running")
      if (!busy || asked()) return ctx.keymap.dispatch("app.exit")
      setAsked(true)
      setTimeout(() => setAsked(false), 5000)
    }

    const mode = (id) => {
      if (ctx.data.session.status(id) !== "running") return "idle"
      const part = ctx.data.session.message.list(id).findLast((m) => m.type === "assistant" && !m.time.completed)?.content.at(-1)
      return part && part.type !== "reasoning" ? "doing" : "thinking" // a tool or the answer; else reading and reasoning
    }

    /** Two pixel rows as one line of lower half blocks (as pixels() in ui.py), equal neighbours joined. */
    const cells = (hi, lo) => [...hi].reduce((out, c, i) => {
      const last = out.at(-1), bg = PIXEL[c], fg = PIXEL[lo[i]]
      if (c === "z") out.push({ bg: G.bk, fg: G.lo, text: "z" })
      else if (last && last.text !== "z" && last.bg === bg && last.fg === fg) last.text += "▄"
      else out.push({ bg, fg, text: "▄" })
      return out
    }, [])

    const Panel = (p) => <box border borderStyle="double" borderColor={G.frame} title={` ${p.title} `} titleColor={G.hi} paddingLeft={p.pad ?? 1}>{p.children}</box>
    const Row = (p) => <box flexDirection="row"><text width={13} fg={G.lo}>{p.name}</text><text wrapMode="none" fg={p.fg ?? G.hi}>{p.value}</text></box>
    const Switch = (p) => <Row name={p.name} value={p.on ? "ON" : "OFF"} fg={p.on ? G.hi : G.lo} />

    const Worm = (p) => {
      const [t, setT] = createSignal(0)
      let next
      const step = () => { setT((n) => n + 1); next = setTimeout(step, mode(p.id) === "idle" ? 700 : 130) }
      next = setTimeout(step, 130)
      onCleanup(() => clearTimeout(next)) // so it costs nothing while the sidebar is hidden
      const lines = () => { const f = frame(mode(p.id), t()); return [0, 2, 4].map((y) => cells(f[y], f[y + 1])) }
      return <Panel title={mode(p.id).toUpperCase()} pad={0}>
        <For each={lines()}>{(l) => <text wrapMode="none"><For each={l}>{(c) => <span style={{ fg: c.fg, bg: c.bg }}>{c.text}</span>}</For></text>}</For>
      </Panel>
    }

    ctx.ui.slot({ append: "sidebar.content", render: (at) => <box backgroundColor={G.bk}>
      <box backgroundColor={asked() ? G.amber : G.mid} onMouseUp={leave}><text wrapMode="none" fg={G.bk}><b>{asked() ? " ◄ STOP THE REPLY? PRESS AGAIN" : " ◄ PROJECTS"}</b></text></box>
      <Worm id={at.sessionID} />
      <Panel title="GOAL"><text wrapMode="word" fg={goal() ? G.hi : G.lo}>{goal() || "None yet. Tell the AI your goal and ask it to save it."}</text></Panel>
      <Panel title="STATUS">
        <Switch name="Tor" on={tor} />
        <Switch name="Performance" on={perf} />
        <Row name="Memory" value={mem() ? `${mem()[0]} of ${mem()[1]} GB` : "-"} />
        <Row name="AI model" value={up() === undefined ? "○ checking" : !up() ? "○ not answering" : tps() ? `● ${tps()} tok/s` : "● ready"} fg={up() === false ? G.amber : G.hi} />
      </Panel>
    </box> })

    // Under the message box, at every window size, in OpenCode's own colours.
    ctx.ui.slot({ append: "prompt.footer.status", render: () => <box flexDirection="row" gap={2} flexShrink={0}>
      <text wrapMode="none" fg={asked() ? ctx.theme.text.feedback.warning.base : ctx.theme.text.base} onMouseUp={leave}>{asked() ? "◄ stop the reply? again to leave" : "◄ projects"}</text>
      <Show when={mem() && !asked()}><text wrapMode="none" fg={ctx.theme.text.muted}>{`${tor ? "Tor  " : ""}${perf ? "Perf  " : ""}${mem()[0]}/${mem()[1]} GB`}</text></Show>
    </box> })

    ctx.ui.slot({ append: "app", render: () => {
      ctx.keymap.layer(() => ({ mode: "global", commands: [{ id: "lokal.projects", title: "Switch project", description: "Close this project and pick another",
        group: "Lokal", palette: true, bind: "<leader>p", slash: { name: "projects" }, run: leave }] }))
      return null
    } })
  },
})
