/** @jsxImportSource @opentui/solid */
// The brain in its tank: how much the project's brain holds, and the clean-up behind a click on it.
import { lstat, readdir } from "node:fs/promises"
import { createEffect, createSignal } from "solid-js"

const LIMIT = 40_000 // characters in brain/INDEX.md and brain/notes/*.md; from here on it is swollen
const SAVED = "The brain as it was before a clean-up" // the commit that each clean-up starts from

const JOB = `Clean up this project's brain now, before any other work and without asking back: brain/INDEX.md and all .md files under brain/notes/.
1. Read brain/INDEX.md and every file that \`find brain/notes -name "*.md"\` lists, each to its last line, a long one in parts. Change nothing before you have read them all.
2. Choose the topics; do not stop to report them. One topic, one file, named for it: brain/notes/<topic>.md. Merge notes on the same topic. Split a note that mixes topics, even if it is the only one and huge. Sort what an earlier clean-up left half done in the same way.
3. Write each topic's file from INDEX.md and all the notes that mention it. Keep, copied exactly: decisions and their reasons, limits, dead ends and why they failed, numbers, dates, names, addresses, paths, commands, open items. Drop: repeats, logs, raw output, and what a later entry replaced. Invent nothing. When unsure, keep it.
4. Take the old notes one by one: read the note again, add what is missing to the topic files, then rm brain/notes/<old>.md. Never rm a topic's file: Shed.md and shed.md are the same file here.
5. Rewrite brain/INDEX.md. Keep its title, its rules and the goal as they are. Then ## Doing, ## Next, ## Done, ## Decisions, ## Notes: one short line per item, ending in its note, such as notes/<topic>.md. Under ## Notes, name every file and what is in it. At most 5,000 characters; what does not fit goes into a note.
6. Check with \`find brain -name "*.md" -exec wc -c {} +\`: aim for less than 20,000 characters in all. Shorten wording for that, once; never drop a fact, even if it stays larger. Every note named in INDEX.md must exist, and every note must be named there.
7. git -C brain add -A && git -C brain commit -m "Brain cleaned up"
If the commit is blocked, condense INDEX.md as the message says and commit again.
Then say in one line what changed. If this came in the middle of other work, go on with that work.`

/** The sizes of the .md files at and under a path. Links are not followed. */
async function measure(path: string): Promise<number[]> {
  const at = await lstat(path).catch(() => undefined)
  if (at?.isDirectory()) return (await Promise.all((await readdir(path).catch(() => [])).map((f) => measure(`${path}/${f}`)))).flat()
  return at?.isFile() && path.endsWith(".md") ? [at.size] : []
}

/** git in the brain. --git-dir: without it git would take the repo around the project when the brain has none. */
async function git(...args: string[]) {
  const run = Bun.spawn(["git", "-C", "brain", "--git-dir=.git", ...args], { stdout: "pipe", stderr: "pipe" })
  const [out, err, code] = await Promise.all([new Response(run.stdout).text(), new Response(run.stderr).text(), run.exited])
  if (code) throw Error(`The brain could not be saved first. ${(err || out).trim().split("\n")[0]}`)
  return out.trim()
}

const about = (n: number) => Number(n.toPrecision(2)).toLocaleString("en")

export function createBrain(ctx: any) {
  const [size, setSize] = createSignal(0)
  const [kept, keep] = ctx.storage.store("brain", { initial: { left: 0 } }) // left: what the last clean-up left, for the next start too
  // The clean-up under way. id: its message in the chat, once sent. late: it was sent while a reply ran. begun: the AI has it.
  const [job, setJob] = createSignal<{ chat?: string; id?: string; late?: boolean; begun?: boolean }>()
  let files = 0, notes = 0 // as last measured. notes: the characters outside INDEX.md
  let saved = "", before = 0, had = 0 // the commit that the clean-up started from, its characters, and those of its notes

  const poll = async () => {
    const [index, rest] = await Promise.all(["brain/INDEX.md", "brain/notes"].map(measure))
    files = index.length + rest.length; notes = rest.reduce((a, b) => a + b, 0); setSize(notes + (index[0] ?? 0))
  }

  const head = () => git("rev-parse", "--short=10", "HEAD")
  /** Whether the newest commit is still one that a clean-up starts from. The AI ends with its own, so then it did not finish. */
  const open = async () => (await git("log", "-1", "--format=%s").catch(() => "")) === SAVED
  /** Commits all of brain/ as it is, even if nothing is new, for open(). Without the commit check, as an INDEX.md over its budget must be saved too. */
  const commit = async () => {
    await git("add", "--all", "--force")
    await git("-c", "core.hooksPath=/dev/null", "commit", "--allow-empty", "-qm", SAVED)
    saved = await head(); await poll(); before = size(); had = notes
  }
  const save = () => commit().catch(() => Bun.sleep(1000).then(commit)) // the AI may be committing just now

  /** In the chat as well, as the next toast replaces this one. */
  const tell = (title: string, message: string, sessionID?: string) => {
    ctx.ui.toast.show({ variant: "error", title, message, duration: 30_000 })
    if (sessionID) ctx.client.session.synthetic({ sessionID, text: `${title}. ${message}`, description: `${title}. ${message}`, resume: false }).catch(() => {})
  }
  const unfinished = (at: string, sessionID?: string) =>
    tell("The clean-up did not finish", `A click on the brain starts it again. The brain as it was is in its commit ${at}.`, sessionID)

  /** Whether no clean-up can start now, and says why. */
  const busy = (sessionID: string) => {
    const chat = ctx.data.session, other = chat.active().some((id: string) => chat.root(id) !== chat.root(sessionID))
    if (job()) ctx.ui.toast.show({ message: "A clean-up of the brain is already under way.", duration: 3000 })
    else if (other) ctx.ui.toast.show({ message: "Another chat is working and may write to the brain. Start the clean-up when it is done.", duration: 6000 })
    return !!job() || other
  }

  const clean = async (sessionID: string, delivery: "steer" | "queue" = "queue") => {
    if (busy(sessionID)) return
    setJob({})
    try {
      const chat = ctx.data.session, runs = () => chat.status(sessionID) === "running", ran = runs()
      await save()
      const late = ran || runs()
      if (chat.get(sessionID)?.revert) await ctx.client.session.revert.commit({ sessionID }) // else the AI would not start; OpenCode does it before a typed message
      const { id } = await ctx.client.session.synthetic({ sessionID, text: JOB, description: `Clean-up of the brain, about ${about(before)} characters`, delivery })
      setJob({ chat: sessionID, id, late })
    } catch (e: any) {
      setJob()
      ctx.ui.toast.show({ variant: "error", title: "No clean-up", message: String(e?.message ?? e), duration: 15_000 })
    }
  }

  const finish = async (sessionID: string) => {
    setJob({}) // still under way for full(), but no longer watched
    await poll()
    const now = size(), index = now > notes, lost = !index || notes < Math.min(had / 20, 5_000)
    const done = !(await open())
    if (lost || done) await keep((s: any) => { s.left = lost ? before : now }).catch(() => {}) // lost: once restored, it must not go the same way again
    setJob()
    if (lost) tell(index ? "Little is left of the brain" : "The clean-up lost brain/INDEX.md", `${about(now)} of ${about(before)} characters. To go back, ask the AI: Restore the brain from its commit ${saved}.`, sessionID)
    else if (!done) unfinished(saved, sessionID)
    else ctx.ui.toast.show({ variant: now < before ? "success" : "info", message: `Brain clean-up: ${about(before)} characters, now ${about(now)}.` })
  }

  // Lokal was closed in the middle of a clean-up, when the files have changed since.
  open().then(async (is) => { if (is && (await git("status", "--porcelain"))) unfinished(await head()) }).catch(() => {})

  createEffect(() => {
    const j = job(), chat = ctx.data.session
    if (!j?.id) return
    const all: any[] = chat.message.list(j.chat), at = all.findIndex((m) => m.id === j.id), since = all.slice(at + 1)
    if (j.begun) {
      // In goal mode the chat rests only at the very end, but each round begins with a message of the goal's.
      const round = since.some((m, i) => m.metadata?.source === "goal" && since.slice(0, i).some((a) => a.type === "assistant"))
      if (round || chat.status(j.chat) !== "running") finish(j.chat)
    } else if (at < 0 && chat.get(j.chat)) return // not on the screen yet; a chat that was deleted goes on to finish()
    else if (!chat.input.has(j.chat, j.id)) {
      setJob({ ...j, begun: true })
      if (j.late) save().catch(async (e) => { // once more, with what that reply added to the brain. Without it the AI could remove what is in no commit
        setJob(); await ctx.client.session.interrupt({ sessionID: j.chat }).catch(() => {})
        tell("The clean-up was stopped", e.message, j.chat)
      })
    } else if (since.some((m) => m.type === "idle")) { // that reply was stopped: so is what waits behind it
      ctx.client.session.inbox.cancel({ sessionID: j.chat, inboxID: j.id }).catch(() => {}); setJob()
    }
  })

  // After a clean-up only once the brain has grown by a quarter, else one that stays large would start the next at once.
  const full = () => !job() && size() >= Math.max(LIMIT, kept.left * 1.25)

  return {
    size,
    /** Its size out of the limit, 0 without a brain, and whether a clean-up is under way: what the tank shows. */
    share: () => size() / LIMIT,
    washing: () => !!job(),
    /** The characters out of the limit and the share, 15K/40K 38%. At most 13 characters, so no share from 1000% on. */
    label() {
      const k = size() / 1000, share = Math.round((size() / LIMIT) * 100)
      return `${+k.toFixed(k < 10 ? 1 : 0)}K/${LIMIT / 1000}K${share < 1000 ? ` ${share}%` : ""}`
    },
    /** Whether it is over the limit. */
    swollen: () => size() >= LIMIT,
    /** Whether it is time for a clean-up. */
    full,
    /** Measures the brain; called every 3 s. */
    poll,
    /** The pop-up behind a click. */
    async ask(sessionID: string) {
      if (busy(sessionID)) return
      const has = `about ${about(size())} characters in ${files} file${files === 1 ? "" : "s"}`
      const yes = await ctx.ui.dialog.confirm({ title: "Optimise the brain?", label: { confirm: "optimise", cancel: "not now" },
        message: `${size() < LIMIT ? `It is still small enough: ${has}, and it is full at ${about(LIMIT)}.` : `It is full: ${has}.`} The AI sorts them into one file per topic and drops repeats. The brain as it is now is saved first.` })
      if (yes) await clean(sessionID)
    },
    /** Saves the present version in the brain's git, then gives the AI the job. steer: at once, queue: after the reply that runs now. */
    clean,
  }
}
