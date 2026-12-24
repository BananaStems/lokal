// The sidebar worm, judged by his pictures alone: node tests/worm.test.ts
import { createWorm, H, W, type Mood, type Picture } from "../scripts/opencode/plugins/lokal-status/worm.ts"

const DIM = 0x005f00, FRAME = 0x008700, LOW = 0x00af5f, BODY = 0x00d75f, LIGHT = 0x87ff87, WHITE = 0xd7ffd7, AMBER = 0xffaf00
const EARTH = 0x003800, PALE = 0xb0d8b0
const MOOD: Record<string, Mood> = { read: "thinking", board: "thinking", lens: "thinking", run: "doing", lift: "doing", type: "doing", bounce: "doing", dig: "doing", sleep: "idle", apple: "idle", bat: "idle", phone: "idle" }
const HIM = 7, PROP = 14 // pixels that may be new between two pictures; see `news`. A clip that is swiped in on his phone may show more, inside the screen only

export const seeded = (a: number) => () => {
  a = (a + 0x6d2b79f5) | 0
  let t = Math.imul(a ^ (a >>> 15), 1 | a)
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296
}

/** What he is at, by the things around him. "" while they come, go or are not there. */
export function what({ px }: Picture) {
  const is = (x: number, y: number, w: number, h: number, ...c: number[]) => {
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) if (x + i < 0 || !c.includes(px[(y + j) * W + x + i])) return false
    return true
  }
  if (is(7, 0, 19, 1, FRAME) && is(7, 1, 1, 7, FRAME) && is(25, 1, 1, 7, FRAME)) return "board"
  if (px.slice(10 * W).filter((c) => c && c <= EARTH && !(c & 0xff00ff)).length > 50) return "dig"
  if (is(6, 13, 1, 3, FRAME) && is(20, 13, 1, 3, FRAME) && is(7, 15, 13, 1, DIM)) return "bounce"
  if (is(15, 2, 3, 1, LOW) && is(5, 6, 1, 1, FRAME) && is(20, 6, 1, 1, DIM)) return "apple"
  for (let y = 3; y < 12; y++) for (let x = 8; x < 23; x++) if (is(x + 4, y - 1, 1, 3, FRAME) && is(x - 1, y - 4, 3, 1, LOW, FRAME) && is(x - 2, y + 3, 5, 1, PALE)) return "lens"
  for (let y = 9; y < 15; y++) for (let x = 5; x < 20; x++) if (is(x, y, 5, 1, FRAME) && is(x + 2, y - 1, 1, 1, BODY, LIGHT) && is(x + 1, y + 1, 3, 1, FRAME) && !(is(x, y + 1, 1, 1, FRAME) && is(x + 4, y + 1, 1, 1, FRAME))) return "bat"
  if (is(2, 15, 22, 1, FRAME, DIM) && is(23, 14, 1, 1, FRAME) && is(22, 7, 1, 4, FRAME)) return "run"
  if (is(5, 15, 16, 1, FRAME) && is(5, 10, 1, 5, FRAME)) return "read"
  for (const x of [12, 13]) if (is(x, 3, 12, 1, FRAME) && is(x, 11, 12, 1, FRAME)) return "type"
  if (is(16, 1, 10, 1, FRAME) && is(25, 2, 1, 14, FRAME)) return "phone"
  for (let y = 0; y < 12; y++) for (let x = 4; x < 7; x++) if (is(x, y, 2, 5, FRAME) && is(x - 1, y + 1, 1, 3, DIM)) return "lift"
  for (let y = 6; y < 12; y++) for (let x = 5; x < 17; x++) if (is(x, y, 5, 1, FRAME) && is(x + 2, y + 1, 1, 1, BODY, LIGHT) && is(x + 1, y - 1, 3, 1, FRAME) && !is(x, y - 1, 1, 1, FRAME) && !is(x + 4, y - 1, 1, 1, FRAME)) return "sleep"
  return ""
}

/** The early bird, or a hook on a line from the ceiling. */
export function rare({ px }: Picture) {
  if (px.filter((c) => c === AMBER).length > 12 && px.some((c, i) => c === FRAME && px[i - 1] !== FRAME && px[i + 8] !== FRAME && px.slice(i, i + 8).every((c) => c === FRAME) && px[i + W + 1] !== FRAME)) return "bird"
  for (let x = 1; x < W - 1; x++) if ([0, 1, 2, 3, 4].every((y) => px[y * W + x] === DIM && !px[y * W + x - 1] && !px[y * W + x + 1])) return "hook"
  return ""
}

/** The black line between the clip he swipes away and the next: its row on the phone's screen, 0 without one. */
export function seam(p: Picture) {
  const rows = what(p) === "phone" ? Array.from({ length: 12 }, (_, i) => i + 2).filter((y) => !p.px[y * W + 22] && !p.px[y * W + 23]) : []
  return rows.length === 1 ? rows[0] : 0
}
const screenOff = (px: number[]) => px.map((c, i) => (i % W > 16 && i % W < 25 && i >= 2 * W && i < 14 * W ? 0 : c))

const rgb = (c: number) => [c >> 16, (c >> 8) & 255, c & 255]
const apart = (a: number, b: number) => Math.max(Math.abs((a >> 16) - (b >> 16)), Math.abs(((a >> 8) & 255) - ((b >> 8) & 255)), Math.abs((a & 255) - (b & 255)))
const between = (c: number, a: number, b: number, most: number) => {
  const [p, q, r] = [c, a, b].map(rgb), k = (p[0] - q[0]) / (r[0] - q[0])
  return k > -0.01 && k <= most && [1, 2].every((i) => Math.abs(q[i] + (r[i] - q[i]) * k - p[i]) < 3)
}
const memo = (f: (c: number) => boolean) => { const known = new Map<number, boolean>([[0, false]]); return (c: number) => known.get(c) ?? (known.set(c, f(c)), known.get(c)!) }
/** His skin: his own two greens, or those with amber in them when he is wired. Nothing else has them. */
const skin = memo((c) => c === BODY || c === LIGHT || between(c, BODY, AMBER, 0.85) || between(c, LIGHT, AMBER, 0.85))
const wideEye = memo((c) => between(c, BODY, WHITE, 1) || between(c, LIGHT, WHITE, 1))

/** Pixels of b, down to line `end`, that have nothing like them within 2 pixels in a. */
function news(a: number[], b: number[], end: number, like: (p: number, q: number) => boolean, count: (c: number) => boolean = () => true) {
  let n = 0
  for (let y = 0; y < end; y++) for (let x = 0; x < W; x++) {
    const c = b[y * W + x]
    if (!count(c) || like(c, a[y * W + x])) continue
    let found = false
    for (let v = Math.max(0, y - 2); v < Math.min(H, y + 3) && !found; v++) for (let u = Math.max(0, x - 2); u < Math.min(W, x + 3) && !found; u++) found = like(c, a[v * W + u])
    if (!found) n++
  }
  return n
}
export const jumps = (a: number[], b: number[]) => ({
  him: Math.max(news(a, b, H, (_, q) => skin(q), skin), news(b, a, H, (_, q) => skin(q), skin)),
  prop: Math.max(news(a, b, H - 2, (p, q) => apart(p, q) < 90), news(b, a, H - 2, (p, q) => apart(p, q) < 90)), // his things come up through the floor
})

/** All of him hangs together, over whatever is in front of him. */
function whole(px: number[]) {
  const seen = new Set<number>(), todo = [px.findIndex(skin)]
  while (todo.length) {
    const p = todo.pop()!, x = p % W, y = (p - x) / W
    if (p < 0 || seen.has(p)) continue
    seen.add(p)
    for (let j = -1; j < 2; j++) for (let i = -1; i < 2; i++) if (x + i >= 0 && x + i < W && y + j >= 0 && y + j < H && px[p + j * W + i]) todo.push(p + j * W + i)
  }
  return px.every((c, p) => !skin(c) || seen.has(p))
}
/** His head, 6 x 5 without its corners, all the way round. */
function head(px: number[]) {
  const his = (x: number, y: number) => ((px[y * W + x] >> 8) & 255) > 175 // brighter than any of his things
  for (let y = 0; y < H - 4; y++) for (let x = 0; x < W - 5; x++) {
    let ok = true
    for (let i = 1; i < 5 && ok; i++) ok = his(x + i, y)
    for (let j = 1; j < 4 && ok; j++) ok = his(x, y + j) && his(x + 5, y + j)
    if (ok && [1, 2, 3, 4].filter((i) => his(x + i, y + 4)).length > 2) return [x, y] // a mouth may be in the last row
  }
}
/** Solid 3 x 3 blocks of him outside his head. A body 2 thick has them only in tight bends. */
function thick(px: number[], [hx, hy]: number[]) {
  let n = 0
  for (let y = 0; y < H - 2; y++) for (let x = 0; x < W - 2; x++) {
    if (x > hx - 3 && x < hx + 6 && y > hy - 3 && y < hy + 5) continue
    let all = true
    for (let i = 0; i < 9 && all; i++) all = skin(px[(y + Math.floor(i / 3)) * W + x + (i % 3)])
    if (all) n++
  }
  return n
}
const count = (px: number[], ...c: number[]) => px.filter((p) => c.includes(p)).length
const things = (px: number[]) => count(px, DIM, FRAME, LOW)

type State = (time: number) => [Mood, boolean]
/** An AI that changes its mind at any moment, also twice in a second. */
export function restless(seed: number): State {
  const r = seeded(seed + 500)
  let mood: Mood = "idle", wired = false, a = 0, b = 20
  return (time) => {
    if (time >= a) { mood = (["idle", "thinking", "doing"] as const)[Math.floor(3 * r())]; a = time + (r() < 0.4 ? 0.1 + 3 * r() : 60 * r()) }
    if (time >= b) { wired = !wired; b = time + (r() < 0.3 ? 4 * r() : 90 * r()) }
    return [mood, wired]
  }
}
/** An AI that keeps to a list of seconds and moods. The last one stays. */
const script = (...parts: [number, Mood, boolean?][]): State => (time) => {
  let end = 0
  const [, mood, wired] = parts.find(([s]) => time < (end += s)) ?? parts.at(-1)!
  return [mood, !!wired]
}
type Shot = Picture & { time: number; name: string }
function film(seed: number, seconds: number, state: State) {
  const worm = createWorm(seeded(seed)), out: Shot[] = []
  for (let time = 0, ms = 0; time < seconds; time += ms / 1000) { const p = worm.step(ms, ...state(time)); out.push({ ...p, time, name: what(p) }); ms = p.wait }
  return out
}
/** What he was at, and from when to when. */
function visits(shots: Shot[]) {
  const out: { name: string; from: number; to: number }[] = []
  for (const { name, time } of shots) if (name) { if (out.at(-1)?.name === name) out.at(-1)!.to = time; else out.push({ name, from: time, to: time }) }
  return out
}

if (import.meta.main) {
  let failed = false
  const check = (ok: unknown, text: string, more: unknown = "") => { if (!ok) failed = true; console.log((ok ? "ok   " : "FAIL ") + text + (ok || more === "" ? "" : `: ${typeof more === "string" ? more : JSON.stringify(more)}`)) }
  const rules = new Map<string, string>() // each with the first moment that broke it
  const rule = (ok: boolean, text: string, where: () => string) => { if (!rules.has(text) || (!ok && !rules.get(text))) rules.set(text, ok ? "" : where()) }
  const seeds = Array.from({ length: 8 }, (_, i) => i + 1)

  // Two hours of a restless AI, picture by picture
  const seen: Record<string, number> = {}, most = { him: 0, prop: 0 }, far = { him: 0, prop: 0 }
  let steps = 0, spent = 0, heads = 0
  for (const seed of seeds) {
    const worm = createWorm(seeded(seed)), state = restless(seed), old: Picture[] = []
    let before = "", clear = true
    for (let time = 0, ms = 0; time < 900; time += ms / 1000) {
      const [mood, wired] = state(time), t0 = performance.now(), p = worm.step(ms, mood, wired, seed % 2 > 0 && time % 200 > 100)
      spent += performance.now() - t0; steps++
      const { px, text } = p, was = old[0], name = what(p), at = head(px), where = () => `seed ${seed}, ${time.toFixed(2)} s, ${mood}${wired ? ", wired" : ""}`
      if (things(px) < 5) clear = true
      if (name) {
        seen[name] = (seen[name] ?? 0) + 1
        rule(name === before || clear, "he puts one thing away before he gets the next", where)
        before = name; clear = false
      }
      if (at) heads++
      rule(W === 27 && H === 16 && px.length === W * H && px !== was?.px, "every picture is a new one of 27 x 16", where)
      rule(px.every((c) => Number.isInteger(c) && c >= 0 && c <= 0xffffff), "all colours are valid", where)
      rule(text.length < 5 && text.every((l) => "zZ?!".includes(l.ch) && Number.isInteger(l.x) && Number.isInteger(l.y) && l.x >= 0 && l.x < W && l.y >= 0 && 2 * l.y < H && l.fg >= 0 && l.fg <= 0xffffff), "few letters, all in the box", where)
      rule((p.wait >= 66 && p.wait <= 80) || (p.wait >= 130 && p.wait <= 500), "the next step is due in 66 to 80 ms, or in 130 and more", where)
      rule(!!at || things(px) > 4 || px.filter(skin).length < 40, "his head is 6 x 5 wherever nothing hides it", where)
      rule(!at || thick(px, at) < 8, "his body is 2 thick", where)
      rule(px.filter((c) => skin(c) || wideEye(c)).length < 66, "he is no bigger than 65 pixels in all", where)
      rule(whole(px) || px.filter(skin).length < 40, "he stays in one piece, but for half of him under the floor", where)
      if (was) {
        const cut = [seam(was), seam(p)], swiped = cut[0] || cut[1], j = swiped ? { him: jumps(was.px, px).him, prop: jumps(screenOff(was.px), screenOff(px)).prop } : jumps(was.px, px)
        rule(!cut[0] || !cut[1] || (cut[0] >= cut[1] && cut[0] - cut[1] < 4), "a clip on his phone only moves up, 3 pixels at a time", where)
        most.him = Math.max(most.him, j.him); most.prop = Math.max(most.prop, j.prop)
        rule(j.him <= HIM, "he never jumps", () => `${where()}, ${j.him} pixels`)
        rule(j.prop <= PROP, "nothing pops in or out", () => `${where()}, ${j.prop} pixels`)
        for (const [a, b] of [[was, p], [p, was]]) for (const l of a.text) rule(((l.fg >> 8) & 255) < 180 || b.text.some((m) => Math.abs(m.x - l.x) < 3 && Math.abs(m.y - l.y) < 2), "letters fade in and out", where)
        if (old[7] && steps % 5 === 0) { const j = jumps(old[7].px, px); far.him = Math.max(far.him, j.him); far.prop = Math.max(far.prop, j.prop) }
      }
      old.unshift(p); old.length = Math.min(old.length, 8); ms = p.wait
    }
  }
  for (const [text, why] of rules) check(!why, text, why)
  check(heads > 0.95 * steps, "his head shows nearly always", heads / steps)
  check(far.him > 3 * HIM && far.prop > 3 * PROP, `new pixels at most: ${most.him} of him, ${most.prop} in all; between pictures half a second apart ${far.him} and ${far.prop}`)
  check(Object.keys(MOOD).every((a) => seen[a] > steps / 100), "every activity turns up", seen)
  check(spent / steps < 0.2, `a step takes ${(spent / steps).toFixed(3)} ms, less than 0.2`)

  // Pace
  const r = seeded(9), flips: [number, Mood][] = Array.from({ length: 300 }, (_, i) => [1 + 2 * r(), i % 2 ? "doing" : "thinking"])
  const busy = seeds.flatMap((seed) => visits(film(seed, 500, script(...flips))).slice(1, -1))
  check(busy.length > 100 && busy.every((v) => v.to - v.from >= 5), "while the AI flips every 1 to 3 s he keeps to a thing for 5 s and more", busy.find((v) => v.to - v.from < 5))
  check(seeds.every((seed) => visits(film(seed, 19, script([12, "doing"], [1.7, "idle"], [9, "doing"]))).filter((v) => v.name !== "sleep").length === 1), "a pause of 1.7 s does not stop him")
  const rests = seeds.map((seed) => { const all = film(seed, 30, script([12, "doing"], [9, "idle"])); return [visits(all).find((v) => MOOD[v.name] === "doing")!.to - 12, visits(all).find((v) => v.from > 12 && MOOD[v.name] === "idle")!.from - 12] })
  check(rests.every(([stop, there]) => stop > 1.9 && stop < 3 && there < 12), "he goes to rest after 2 s of idle", rests)
  const starts = seeds.map((seed) => { const all = visits(film(seed, 60, script([40, "idle"], [9, "doing"]))); return [all.findLast((v) => MOOD[v.name] === "idle")!.to - 40, all.find((v) => MOOD[v.name] === "doing")!.from - 40] })
  check(starts.every(([up, there]) => up < 1 && there < 6), "he is up within a second when work starts", starts)
  for (const mood of ["doing", "idle", "thinking"] as const) {
    const all = seeds.slice(0, 4).flatMap((seed) => visits(film(seed, 600, script([9, mood]))).filter((v) => MOOD[v.name] === mood).slice(mood === "idle" ? 1 : 0, -1)), names = new Set(all.map((v) => v.name))
    const mine = Object.keys(MOOD).filter((a) => MOOD[a] === mood)
    check(names.size === mine.length && all.every((v) => v.to - v.from > 18 && v.to - v.from < 45), `${mood}: another thing every 20 to 40 s, ${[...names].join(", ")}`, all.find((v) => v.to - v.from <= 18 || v.to - v.from >= 45) ?? [...names])
    check(seeds.slice(0, 4).every((seed) => { const all = visits(film(seed, 600, script([9, mood]))).map((v) => v.name).filter((n) => MOOD[n] === mood).slice(mood === "idle" ? 1 : 0); return all.every((n, i) => new Set(all.slice(i - (i % mine.length), i + 1)).size === (i % mine.length) + 1) }), `${mood}: nothing twice before the others have had their turn`)
  }

  // He takes notice
  const jobs = [30, 90, 620].map((s) => seeds.slice(0, 5).map((seed) => film(seed, s + 14, script([s, "doing"], [9, "idle"])).filter((p) => p.time > s + 2)))
  const tops = (shots: Shot[]) => shots.filter((s) => s.time < shots[0].time + 6 && !things(s.px)).map((s) => head(s.px)?.[1] ?? 9)
  check(jobs[0].every((shots) => { const y = tops(shots), up = y.indexOf(Math.min(...y)); return y[up] < 8 && y.slice(up).some((v) => v > y[up] + 1) && !shots.some((s) => s.time < shots[0].time + 4 && count(s.px, AMBER)) }), "after a short job he rears up and nods")
  check(jobs[1].every((shots) => Math.min(...tops(shots.map((s) => ({ ...s, px: s.px.map((c) => (skin(c) ? c : 0)) })))) < 3 && shots.some((s) => count(s.px, AMBER) > 2)), "after a minute of work he leaps, and there is confetti")
  check(jobs[2].every((shots) => shots.find((s) => MOOD[s.name] === "idle")?.name === "sleep"), "after ten minutes of work he drops, and sleeps")
  const calls = (swollen: boolean) => seeds.slice(0, 4).map((seed) => { const w = createWorm(seeded(seed)), out: { time: number; px: number[] }[] = []; for (let time = 0, ms = 0; time < 1200; time += ms / 1000) { const p = w.step(ms, time % 60 < 30 ? "doing" : "thinking", false, swollen); if (p.tap) out.push({ time, px: p.px }); ms = p.wait } return out })
  const taps = calls(false)
  check(taps.every((t) => t.length > 3 && t.length < 30 && t.every(({ time, px }, i) => px.some((c, p) => p % W === W - 1 && p > 11 * W && skin(c)) && (i % 2 ? time - t[i - 1].time < 1.5 : !i || time - t[i - 1].time > 60))), "now and then he taps twice on the wall by the tank", taps.map((t) => t.map(({ time }) => Math.round(time))))
  check(calls(true).every((t) => !t.length), "a swollen brain he does not touch")
  const nights = seeds.slice(0, 3).map((seed) => { const w = createWorm(seeded(seed)), out: [string, number][] = []; for (let time = 0, ms = 0; time < 5400; time += ms / 1000) { const p = w.step(ms, "idle", false), n = rare(p); if (n && time - (out.at(-1)?.[1] ?? -99) > 20) out.push([n, time]); else if (n) out.at(-1)![1] = time; ms = p.wait } return out })
  check(nights.every((n) => n.length > 3 && n.every(([, time], i) => !i || time - n[i - 1][1] > 590) && new Set(n.map(([a]) => a)).size === 2), "a surprise at most every ten minutes", nights.map((n) => n.map(([a, t]) => `${a} ${Math.round(t)}`)))

  // The phone: his tail swipes
  const back: Record<number, number> = {}, tip = (px: number[]) => px.findIndex((c, i) => i % W > 16 && skin(c)) // the highest of him on the screen
  let clips = 0, up = 0, along = 0
  for (const seed of seeds) film(seed, 900, script([9, "idle"])).forEach((s, i, all) => {
    if (s.name !== "phone" || !i) return
    const was = all[i - 1], [a, b] = [seam(was), seam(s)], [from, to] = [tip(was.px), tip(s.px)].map((p) => (p < 0 ? 0 : Math.floor(p / W)))
    back[s.px[3 * W + 24]] = (back[s.px[3 * W + 24]] ?? 0) + 1
    if (!a && b) clips++
    if (a && b && to && from > to) { up++; if (a > b) along++ }
  })
  const kinds = Object.entries(back).filter(([c, n]) => +c && n > 99).length
  check(clips > 200 && up > 2 * clips && along > 0.95 * up && kinds > 7, `on his phone a clip goes up with the tip of his tail: ${clips} swipes, ${along} of ${up} steps together, ${kinds} kinds of clip`)

  // Wired
  const wild = seeds.map((seed) => {
    const all = film(seed, 90, script([15, (["idle", "thinking", "doing"] as const)[seed % 3]], [40, (["idle", "thinking", "doing"] as const)[seed % 3], true], [35, (["idle", "thinking", "doing"] as const)[seed % 3]]))
    const on = all.find((s) => s.time > 15 && !count(s.px, FRAME))!.time // he may have to come out of his book first
    const from = (a: number, b: number) => all.filter((s) => s.time >= a && s.time < b), eyes = (s: Shot) => count(s.px, WHITE) > 4
    return {
      eyes: from(16, 55).filter((s) => eyes(s) || s.name === "lens").length / from(16, 55).length,
      lap: from(on, on + 4).some((s) => (head(s.px)?.[1] ?? 9) < 2 && !count(s.px, FRAME)) && from(on, on + 4).some((s) => s.px.filter((c) => skin(c) && c !== BODY && c !== LIGHT).length > 9),
      back: all.find((s) => s.time > on + 0.8 && s.name)!.time - on,
      calm: from(60, 90).filter((s) => eyes(s) || s.px.some((c) => skin(c) && c !== BODY && c !== LIGHT)).length / from(60, 90).length,
      work: all.find((s) => s.time > 55.8 && s.name)!.time - 55,
    }
  })
  check(wild.every((w) => w.eyes > 0.8), "wired: wide eyes", wild)
  check(wild.every((w) => w.lap), "wired: a lap over the ceiling, with amber in his green", wild)
  check(wild.every((w) => w.back > 3 && w.back < 7.5), "wired: back at it after about 3 s and the way there", wild)
  check(wild.every((w) => w.calm < 0.35 && w.work < 9), "wired no more: he calms down and goes on", wild)

  // Any clock
  const [a, b] = [0, 1].map(() => { const w = createWorm(seeded(5)), state = restless(5), out: Picture[] = []; for (let i = 0; i < 4000; i++) out.push(w.step(70, ...state(i * 0.07))); return JSON.stringify(out) })
  check(a === b, "the same random numbers and steps give the same pictures")
  const w = createWorm(seeded(3)), dice = seeded(4), state = restless(3), odd: string[] = []
  let was = w.step(0, "idle", false), slow = 0
  for (let i = 0; i < 20000; i++) {
    const ms = [0, 0.4, 16, 80, 300, 5000, 3.6e6, 1e12][Math.floor(8 * dice())], t0 = performance.now(), p = w.step(ms, ...state(i / 5))
    slow = Math.max(slow, performance.now() - t0)
    if (!p.px.every((c) => Number.isInteger(c) && c >= 0) || !(whole(p.px) || p.px.filter(skin).length < 40)) odd.push(`broken picture after ${ms} ms`)
    if (jumps(was.px, p.px).him > HIM) odd.push(`a jump after ${ms} ms`)
    if (!ms && JSON.stringify([p.px, p.text]) !== JSON.stringify([was.px, was.text])) odd.push("another picture after 0 ms")
    was = p
  }
  check(!odd.length && slow < 50, `steps from 0 to a billion seconds: he carries on, ${slow.toFixed(1)} ms at most`, odd[0] ?? "")
  const night = film(2, 300, script([9, "idle"])), slept = night.filter((s) => s.name === "sleep"), still = slept.filter((s) => s.wait >= 200)
  check(still.length * 220 > (slept.length - still.length) * 70, "asleep he mostly asks for fewer steps", `${still.length} of ${slept.length}`)
  check(night.every((s, i) => s.wait < 200 || !night[i + 1] || s.px.filter((c, j) => apart(c, night[i + 1].px[j]) > 40).length < 20), "and little changes in between")

  console.log(failed ? "FAILED" : "all passed")
  process.exitCode = failed ? 1 : 0
}
