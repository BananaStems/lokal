/** @jsxImportSource @opentui/solid */
// Lokal's part of the OpenCode screen: the way back to the launcher, the Tor switch, and the sidebar's worm, goal, context and status.
// Runs inside the agent's sandbox. Run tests/opencode-panels.test.py after an OpenCode update.
import { Plugin } from "@opencode/plugin/tui"
import { RGBA, TextAttributes } from "@opentui/core"
import { useTerminalDimensions } from "@opentui/solid"
import { readFileSync, writeFileSync } from "node:fs"
import { totalmem } from "node:os"
import { createEffect, createMemo, createRoot, createSignal, For, on as when, onCleanup, onMount, Show } from "solid-js"
import { createBrain } from "./brain"
import { goalOf, instruction } from "./goal"
import { createMethhead, UNSANDBOXED } from "./methhead"
import { BH, BW, createTank } from "./tank"
import { createWorm, H, W } from "./worm"

// Set by agent.sh. Not by ALL_PROXY, which a user's own shell can set, nor by port 9050, where Tor answers in open mode too.
const on = { Tor: !!process.env.LOKAL_START?.startsWith("project-tor") }, perf = process.env.AGENT_PERF === "1"
// Where a switch is asked for; the launcher reads it once OpenCode has closed. Unset in a window too small for the launcher: no switches.
const REQUEST = process.env.LOKAL_SWITCH, to = (name) => (on[name] ? "off" : "on")
const MODEL = "http://127.0.0.1:8080"
// The launcher's colours (scripts/dash/ui.py). The panels paint their own black, so a light theme reads the same.
const G = { bk: "#000000", dim: "#005f00", frame: "#008700", lo: "#00af5f", mid: "#00d75f", hi: "#87ff87", amber: "#ffaf00" }
/** The double border of a box that has another one to its left. */
const BESIDE = { topLeft: "╦", bottomLeft: "╩", topRight: "╗", bottomRight: "╝", horizontal: "═", vertical: "║", topT: "╦", bottomT: "╩", leftT: "╠", rightT: "╣", cross: "╬" }
const WIDE = 52 // columns of the sidebar; OpenCode's own are 42
const NO_GOAL = "None yet. Tell the AI your goal and ask it to save it."
/** The row of an MCP connector by its state: words and colour. A disabled one has none. */
const CONNECTOR = { connected: ["● connected", G.hi], pending: ["○ connecting", G.hi], failed: ["○ error", G.amber], needs_auth: ["○ sign in", G.amber] }

/** 0xRRGGBB as the drawing engine wants it. */
const ink = (n) => RGBA.fromInts(n >> 16, (n >> 8) & 255, n & 255)

const sh = (...cmd) => new Response(Bun.spawn(cmd, { stderr: "ignore" }).stdout).text()
const get = (path) => fetch(MODEL + path, { signal: AbortSignal.timeout(2500) }).then((r) => r.text())

/** Memory as scripts/dash/status.py counts it. */
async function memory() {
  const vm = await sh("vm_stat")
  const n = (k) => Number(vm.match(new RegExp(k + ":?\\s+(\\d+)"))?.[1] ?? 0)
  const used = (n("Pages active") + n("Pages wired down") + n("Pages occupied by compressor")) * n("page size of")
  return [used, totalmem()].map((b) => Math.round(b / 2 ** 30))
}

/** The first sentence, at most 100 characters: the sidebar's goal. The pop-up shows all of it. After a short word a dot ends none: "1.", "Dr.". */
function short(text) {
  const line = text.split("\n")[0], s = line.match(/^.*?\p{L}{4}[.!?](?=\s|$)/u)?.[0] ?? line
  return s.length > 100 ? s.slice(0, 99).replace(/\s+\S*$/, "") + "…" : s
}

export default Plugin.define({
  id: "lokal.status",
  // OpenCode runs this outside of Solid, so only a root of its own gets cleaned up: by what this returns, when the plugin is turned off or loaded again.
  setup: (ctx) => createRoot((dispose) => {
    const [mem, setMem] = createSignal(), [up, setUp] = createSignal(), [tps, setTps] = createSignal(0), [noted, setNoted] = createSignal() // noted: the goal in the notes, undefined until they were read
    const worm = createWorm(), tank = createTank(), brain = createBrain(), methhead = createMethhead(ctx, { goal: noted, up })
    /** The goal that counts: in methhead mode the one that the user confirmed. */
    const goal = () => methhead.goal() ?? noted() ?? ""
    const poll = () => {
      brain.poll().catch(() => {})
      memory().then(setMem).catch(() => {})
      // Later on, a file that is empty or gone is one that is being written. give() again: OpenCode may not have answered the last time.
      Bun.file("brain/INDEX.md").text().catch(() => "").then((md) => { if (md || noted() === undefined) setNoted(goalOf(md)); give() }).catch(() => {})
      // /health answers at once even while the model reads a long chat; /metrics may not, so it only gives the speed.
      get("/health").then((t) => setUp(t.includes('"ok"')), () => setUp(false))
      get("/metrics").then((t) => setTps(Math.round(Number(t.match(/^llamacpp:predicted_tokens_seconds\s+(\S+)/m)?.[1] ?? 0)))).catch(() => {})
    }
    poll()
    const timer = setInterval(poll, 3000)
    onCleanup(() => clearInterval(timer))

    const stash = () => { try { return readFileSync(`${process.env.XDG_STATE_HOME}/opencode/prompt-stash.jsonl`, "utf8") } catch { return "" } }
    /** A half-typed message, which leave() put into OpenCode's own stash, goes back into the message box. */
    const unstash = () => {
      try {
        const last = JSON.parse(stash().trim().split("\n").at(-1))
        // shortcut: fresh means ours, an older one was stashed by hand; if that goes wrong, pass the launcher a mark. The wait: the box must be drawn.
        if (Date.now() - last.timestamp < 600_000) setTimeout(() => ctx.keymap.dispatch("prompt.stash.pop"), 500)
      } catch {} // nothing stashed
    }
    // From the launcher: go on with the last chat, or after a switch with the one that was open ("new": the start screen).
    // OpenCode's own --continue shows an error in a project with none.
    const chat = process.env.LOKAL_CHAT
    if (ctx.ui.router.current().type === "home") { // else the plugin was loaded again, in an open chat
      if (process.env.LOKAL_UI === "1" && chat !== "new")
        (chat ? ctx.client.session.get({ sessionID: chat }) : ctx.client.session.list({ limit: 1, order: "desc", parentID: null, archived: false, directory: process.cwd() }).then((r) => r.data[0]))
          .then((s) => { if (s) ctx.ui.router.navigate({ type: "session", sessionID: s.id }) }).catch(() => {}).then(unstash)
      else unstash()
    }

    // The buttons themselves carry the warning: OpenCode's pop-up message would cover the sidebar's.
    const [asked, setAsked] = createSignal("")
    let forget, closing
    /** what: "projects", or the switch to turn ("Tor"). A warning counts for what was pressed only. */
    const leave = (what) => {
      if (closing) return
      if (ctx.data.session.active().length && asked() !== what) {
        clearTimeout(forget)
        forget = setTimeout(() => setAsked(""), 5000)
        return setAsked(what)
      }
      if (what !== "projects") {
        try { writeFileSync(REQUEST, `${what.toLowerCase()} ${to(what)} ${here() ?? "new"}`) }
        catch (e) { return ctx.ui.toast.show({ variant: "error", title: `${what} was not switched`, message: String(e?.message ?? e) }) }
      }
      closing = true
      const before = stash(), end = Date.now() + 500
      ctx.keymap.dispatch("prompt.stash") // a half-typed message; does nothing when the box is empty
      // OpenCode may write the stash a moment later: close a tick after the file has changed (its lock is let go by then), or at the limit.
      const wait = (saved) => setTimeout(() => {
        if (!saved && Date.now() < end) return wait(stash() !== before)
        ctx.renderer.setTerminalTitle("") // this and the next line are OpenCode's app.exit, which a question of the AI or a permission prompt would catch
        ctx.renderer.destroy()
      }, 50)
      wait()
    }

    /** The chat on the screen; none on the start screen. */
    const here = () => { const at = ctx.ui.router.current(); return at.type === "session" ? at.sessionID : undefined }

    const given = new Map() // per chat: the goal that it last got in this run
    /** Gives the goal to the chat on the screen, as an instruction that OpenCode repeats after a summary. Not before its first reply: every
     *  project shares the saved start (scripts/session-start). Only a new text, as each one is more for the model to read. */
    const give = () => {
      const id = here() && ctx.data.session.root(here()), text = goal(), entry = ctx.client.session.instructions.entry
      if (!id || noted() === undefined || given.get(id) === text || !ctx.data.session.message.list(id)?.some((m) => m.type === "assistant")) return
      given.set(id, text)
      const at = { sessionID: id, key: "lokal.goal" }
      ;(text ? entry.put({ ...at, value: instruction(text) }) : entry.remove(at)).catch(() => given.delete(id))
    }
    createEffect(give)
    createEffect(when(noted, (now, was) => { // in methhead mode the chat says it
      if (was !== undefined && methhead.goal() === undefined) ctx.ui.toast.show({ title: "The project's goal has changed", message: short(now) || NO_GOAL, variant: "info" })
    }))

    const mode = (id) => {
      if (ctx.data.session.status(id) !== "running") return "idle"
      const part = ctx.data.session.message.list(id).findLast((m) => m.type === "assistant" && !m.time.completed)?.content.at(-1)
      return part && part.type !== "reasoning" ? "doing" : "thinking" // a tool or the answer; else reading and reasoning
    }

    /** Letting go of a text selection here is no click. The buttons' own text is not selectable, as a quick second press would select a word. */
    const click = (run) => () => { if (!ctx.renderer.getSelection()?.getSelectedText()) run?.() }
    const Panel = (p) => <box border={p.border ?? true} borderStyle="double" customBorderChars={p.chars} borderColor={G.frame} title={` ${p.title} `} titleColor={G.hi} paddingLeft={p.pad ?? 1}
      bottomTitle={p.more} bottomTitleAlignment="right" onMouseUp={click(p.onClick)}>{p.children}</box>
    const Row = (p) => <box flexDirection="row" onMouseUp={click(p.onClick)}><text width={17} fg={G.lo}>{p.name}</text><text wrapMode="none" fg={p.fg ?? G.hi}>{p.value}</text></box>
    const Switch = (p) => <Row name={p.name} value={p.on ? "ON" : "OFF"} fg={p.on ? G.hi : G.lo} />
    /** A switch with its button. Its name, ON or OFF, the button or the warning: 17 + 4 + 17 columns. */
    const Turn = (p) => <box flexDirection="row"><box width={21}><Switch name={p.name} on={on[p.name]} /></box>
      <Show when={REQUEST}><text wrapMode="none" selectable={false} fg={asked() === p.name ? G.amber : G.mid} onMouseUp={click(() => leave(p.name))}>{asked() === p.name ? "[stop the reply?]" : `[turn ${to(p.name)}]`}</text></Show></box>

    /** The worm and, in the box next to his, the brain in its tank. The two boxes share a border. */
    const Worm = (p) => {
      let box, next, him, vat, then = performance.now()
      const step = () => {
        const now = performance.now(), ms = now - then, is = mode(p.id), wired = methhead.on(p.id)
        him = worm.step(ms, is, wired); then = now
        vat = tank(ms, brain.share(), him.tap)
        box?.requestRender(); next = setTimeout(step, Math.min(him.wait, vat.wait))
      }
      step()
      onCleanup(() => clearTimeout(next)) // so it costs nothing while the sidebar is hidden
      /** Two pixel rows as one line of underlined lower half blocks, as pixels() in ui.py. */
      const paint = (at, to, px, wide) => px.forEach((c, i) => {
        const x = i % wide, y = Math.floor(i / wide)
        if (y % 2 === 0) to.setCell(at.screenX + x, at.screenY + y / 2, "▄", ink(px[i + wide]), ink(c), TextAttributes.UNDERLINE)
      })
      return <box ref={box} flexDirection="row">
        <Panel title={methhead.on(p.id) ? "METHHEAD" : mode(p.id).toUpperCase()} more={methhead.on(p.id) ? ` ${mode(p.id).toUpperCase()} ` : undefined} pad={0} border={["top", "left", "bottom"]}>
          <box width={W} height={H / 2} renderAfter={function (to) {
            paint(this, to, him.px, W)
            for (const c of him.text) to.setCell(this.screenX + c.x, this.screenY + c.y, c.ch, ink(c.fg), ink(him.px[2 * c.y * W + c.x]), 0)
          }} />
        </Panel>
        <Panel title="BRAIN" pad={0} chars={BESIDE}>
          <box width={BW} height={BH / 2} marginLeft={1} marginRight={1} renderAfter={function (to) { paint(this, to, vat.px, BW) }} />
          <text alignSelf="center" wrapMode="none" fg={G.hi}>{brain.label()}</text>
        </Panel>
      </box>
    }

    /** The chat's size, counted as OpenCode does: its last reply since the latest summary, and none that was undone. max: where it is
     *  summarised, the context less the buffer of opencode.jsonc, or of scripts/agent.sh for a smaller context. */
    const used = (id) => {
      const chat = ctx.data.session.get(id), all = ctx.data.session.message.list(id), undone = chat?.revert ? all.findIndex((m) => m.id === chat.revert.messageID) : -1
      const now = undone < 0 ? all : all.slice(0, undone), m = now.findLast((m) => (m.type === "assistant" && m.tokens) || (m.type === "compaction" && m.status === "completed"))
      const size = ctx.data.location.model.list(chat?.location)?.find((x) => x.providerID === m?.model?.providerID && x.id === m.model.id)?.limit.context
      if (m?.type !== "assistant" || !size) return
      // shortcut: a CTX of 26,000 or less, set by hand, shows a max below zero; the installer saves 65,536 or more.
      const max = size - (size < 262144 ? 26000 : 62144)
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
      const lines = () => `${goal() || NO_GOAL}\n\n# Latest summary of this chat${when}\n\n${p.last?.summary.trim() ?? "None yet. One is written when the chat reaches its limit, or with /compact."}`.split("\n")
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

    /** The chat's connectors, as OpenCode's own block found them; none until the list is loaded. */
    const connectors = (id) => (ctx.data.location.mcp.server.list(ctx.data.session.get(id)?.location) ?? []).filter((c) => CONNECTOR[c.status.status])

    /** OpenCode has no setting for these, so its own boxes are changed from here, before the first drawing: the chat's name above
     *  the panels is hidden, they start at the very top, and the sidebar is WIDE. The name is known by its only part, a text that can
     *  be renamed; an OpenCode that is built differently stays as it is. */
    const fit = (panels) => onMount(() => {
      try {
        let scroll = panels
        while (!("scrollTop" in scroll)) scroll = scroll.parent
        const bar = scroll.parent, around = bar.parent, [name] = bar.getChildren(), [text, more] = name.getChildren()
        if (!("rename" in text) || more) return
        name.visible = false
        bar.paddingTop = 0
        bar.minWidth = around.minWidth = WIDE // OpenCode sets the width again and again, but never the least width
        onCleanup(() => { if (!around.isDestroyed) around.minWidth = 0 }) // its terminal opens in the same place
      } catch {}
    })

    ctx.ui.slot({ prepend: "sidebar.content", render: (at) => <box ref={fit} backgroundColor={G.bk}>
      <box border borderColor={asked() === "projects" ? G.amber : G.frame} paddingLeft={1} marginBottom={2} onMouseUp={click(() => leave("projects"))}>
        <text wrapMode="none" selectable={false} fg={asked() === "projects" ? G.amber : G.mid}>{asked() === "projects" ? "◄ Stop the reply? Press again" : "◄ Back to projects"}</text></box>
      <Worm id={at.sessionID} />
      <Panel title="GOAL" more=" ► SUMMARY " onClick={() => openSummary(at.sessionID)}><text wrapMode="word" fg={goal() ? G.hi : G.lo}>{short(goal()) || NO_GOAL}</text></Panel>
      <Panel title="STATUS">
        <Show when={UNSANDBOXED}><Row name="Sandbox" value="SANDBOX OFF" fg={G.amber} /></Show>
        <Turn name="Tor" />
        <box flexDirection="row"><box width={21}><Switch name="Methhead" on={methhead.on(at.sessionID)} /></box>
          <text wrapMode="none" selectable={false} fg={G.mid} onMouseUp={click(() => methhead.toggle(at.sessionID))}>{methhead.on(at.sessionID) ? "[turn off]" : "[turn on]"}</text></box>
        <Switch name="Performance" on={perf} />
        <Row name="Memory" value={mem() ? `${mem()[0]} of ${mem()[1]} GB` : "-"} />
        <Row name="AI model" value={up() === undefined ? "○ checking" : !up() ? "○ not answering" : tps() ? `● ${tps()} tok/s` : "● ready"} fg={up() === false ? G.amber : G.hi} />
        <For each={connectors(at.sessionID)}>{(c) => <Row name={c.name.length > 16 ? c.name.slice(0, 15) + "…" : c.name}
          value={CONNECTOR[c.status.status][0]} fg={CONNECTOR[c.status.status][1]} onClick={() => ctx.keymap.dispatch("mcp.list")} />}</For>
      </Panel>
    </box> })
    // OpenCode's footer does not scroll, so this stays at the bottom. The margin: as wide as the panels above.
    ctx.ui.slot({ append: "sidebar.footer", render: (at) => <box marginRight={1} backgroundColor={G.bk}><Context id={at.sessionID} /></box> })

    // Without the sandbox: whether the bottom line has 23 columns, for the button and SANDBOX OFF. A running reply leaves fewer at 80.
    const [room, setRoom] = createSignal(true)
    // Under the message box, at every window size, in OpenCode's own colours. While a reply runs, what does not fit beside "esc interrupt" wraps out of sight, the last first.
    ctx.ui.slot({ append: "prompt.footer.status", render: () => <box flexDirection="row" flexWrap="wrap" height={1} overflow="hidden" columnGap={2} minWidth={10} onSizeChange={UNSANDBOXED ? function () { setRoom(this.width >= 23) } : undefined} flexShrink={!asked() && here() && ctx.data.session.status(here()) === "running" ? 999 : 0}>
      <text wrapMode="none" selectable={false} fg={asked() ? ctx.theme.text.feedback.warning.base : ctx.theme.text.base} onMouseUp={click(() => leave("projects"))}>{!asked() ? (room() ? "◄ projects" : "◄") : `◄ stop the reply? again ${asked() === "projects" ? "to leave" : `for ${asked()}`}`}</text>
      <Show when={UNSANDBOXED}><text wrapMode="none" selectable={false} fg={G.amber}>SANDBOX OFF</text></Show>{/* also in the reduced line: a window without the sidebar has no other sign */}
      <For each={mem() && !asked() ? [here() && methhead.on(here()) && "Methhead", on.Tor && "Tor", perf && "Perf", `${mem()[0]}/${mem()[1]} GB`].filter(Boolean) : []}>{(t) => <text wrapMode="none" fg={ctx.theme.text.muted}>{t}</text>}</For>
    </box> })

    ctx.ui.slot({ append: "app", render: () => {
      ctx.keymap.layer(() => ({ mode: "global", commands: [{ id: "lokal.projects", title: "Switch project", description: "Close this project and pick another",
        group: "Lokal", palette: true, bind: "<leader>p", slash: { name: "projects" }, run: () => leave("projects") },
        { id: "lokal.methhead", title: `Turn methhead mode ${methhead.on(here()) ? "off" : "on"}`, description: "Work on the goal until it is met, with no questions",
          group: "Lokal", palette: true, slash: { name: "methhead" }, run: () => methhead.toggle(here()) },
        // For windows without the sidebar.
        ...(REQUEST ? Object.keys(on) : []).map((name) => ({ id: `lokal.${name.toLowerCase()}`, title: `Turn ${name} ${to(name)}`, description: `Reopen the chat with ${name} ${to(name)}`,
          group: "Lokal", palette: true, slash: { name: name.toLowerCase() }, run: () => leave(name) }))] }))
      return null
    } })
    return dispose
  }),
})
