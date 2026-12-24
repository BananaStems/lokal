// The sidebar worm. No imports, so it can be tested and drawn outside OpenCode.
export const W = 27, H = 16 // pixels; two rows make one line on the screen
export type Mood = "idle" | "thinking" | "doing"
/** px: W * H colours 0xRRGGBB, row by row, 0 is black. text: letters on top, x in pixels, y in lines. wait: ms until the next step is worth drawing. tap: his tail has just tapped on the wall to his right. */
export type Picture = { px: number[]; text: { x: number; y: number; ch: string; fg: number }[]; wait: number; tap?: boolean }

const DIM = 0x005f00, FRAME = 0x008700, LOW = 0x00af5f, BODY = 0x00d75f, LIGHT = 0x87ff87, WHITE = 0xd7ffd7, PALE = 0xb0d8b0, AMBER = 0xffaf00, EARTH = 0x003800
const INK: Record<string, number> = { r: DIM, d: FRAME, o: LOW, w: WHITE, a: AMBER, b: 0x7f5800, g: PALE, p: 0xd7305f, c: 0x2f9fbf, s: 0xcf9f6f, k: 0xa7afa7, x: 0 }
const HEAD = [" mmmm ", "mmmmmm", "mmmmmm", "mmmmmm", " mmmm "]
/** Bits that are more than a dot, by age, five pictures a second. */
const FILMS: Record<string, string[][]> = {
  puff: [["d"], ["dd", "dr"], [" d ", "drr", " r "], [" r ", "r r", " r "]],
  page: [["oo", "oo"], ["ooo"], ["oo", "oo"], ["o", "o", "o"], ["oo", "oo"], ["ooo"], ["oo", "oo"]],
}
const SHADES = ["rrrrrrr", " rw rw", " rr rr"], MUG = ["oro", "ooo", "ooo"], CLOUD = ["   ddd dd   ", " dd   d  dd ", "d          d", "d          d", "d          d", " dd      dd ", "   dddddd   "]
const DREAMS = [["  d  ", "oo oo", "ooooo", " ooo "], [" o o ", "ooooo", " ooo ", "  o  "], ["", "d    d", "dooood", "d    d"]]
const APPLE = ["         rooo   ", "        r ooo   ", "  dddd  r dddd  ", " dddddd rddddddr", "dddddddddddddddr", "doodddddddddddrd", "doddddddddddddrr", "doddddddddddddrr", "ddddddddddddddrr", "ddddddddddddddrr", " dddddddddddddr ", " ddddddddddddrr ", "  dddddddddddr  ", "   ddddd ddrr   "]
/** What he draws on the board, 15 x 5. The first one needs a second thought. */
const CHALK = [
  ["x     x     xxx", "x  x  x xxx   x", "x xxx x     xxx", "x  x  x xxx   x", "x     x     xxx"],
  ["   xxxxxx     x", " xx      xx xxx", "x  x       xx x", " xx      xx xxx", "   xxxxxx     x"],
  ["x             x", "x      x    xx ", "x     x x  x   ", "x  xxx   xx    ", "xxxxxxxxxxxxxxx"],
], TWO = ["xxx", "  x", "xxx", "x  ", "xxx"]
const FINDS = [["gg   gg", "ggggggg", "gg   gg"], [" ooo ", "owooo", "ooooo", " ooo ", "  o  "], [" ggg ", "grgrg", "ggggg", " g g "], [" aa ", "awaa", "aaaa", " aa "], [" ooo ", " ooo ", " oooo", " ooooo", " ddddd"]]
const BIRD = [" dddddddd ", " dwwddwwd ", " dwrddrwd ", " dddddddd ", "  aaaaaa  ", "   aaaa   ", "   abba   ", "    aa    "]
/** The clips on his phone, 7 wide: the colour behind, which picture when, six a second, and the pictures. */
const CLIPS: [number, string, ...string[]][] = [
  [0x3f1658, "0121", "  sss s/  sss p/ ppppp /p ppp  /s ccc  /  c cc / kk   k", "  sss  /  sss  / ppppp /p ppp p/s ccc s/  c c  /  k k  ", "s sss  /p sss  / ppppp /  ppp p/  ccc s/ cc c  /k   kk "], // a dance
  [0x00504f, "00000001", "a     a/aa   aa/aaaaaaa/axaaaxa/axaaaxa/aaapaaa/ akkka /  aaa  ", "a     a/aa   aa/aaaaaaa/aaaaaaa/abaaaba/aaapaaa/ akkka /  aaa  "], // a cat
  [0x34343f, "012", "k      /       /  aaa  / accca /aaaaaaa/axaaaxa/ x   x / kk  kk", "k      /       /  aaa  / accca /aaaaaaa/axaaaxa/ x   x /kk  kk ", "k      /       /  aaa  / accca /aaaaaaa/axaaaxa/ x   x /k  kk  "], // a taxi
  [0x58000f, "000111", " kkkkk /kkkkkkk/kxxkxxk/kxxkxxk/kkkxkkk/ kkkkk / kxkxk ", " kkkkk /kkkkkkk/kxxkxxk/kxxkxxk/kkkxkkk/ kkkkk /       / kxkxk "], // doom
  [0x4f3a08, "01", " bbbbb /bbbbbbb/bsssssb/bxsssxb/ sssss / sxxxs /  sss  / ccccc ", " bbbbb /bbbbbbb/bsssssb/bxsssxb/ sssss / ssxss /  sss  / ccccc "], // somebody who knows better
  [0x16164a, "01234", "   k   /       /   a   /       /       /   p   /       /xx xx x", "       /  c c  /       /  c c  /   p   /  p p  /   p   /xx xx x", "  c c  / c   c /       / c   c / pp pp /p     p/ pp pp /xx xx x", " c   c /c     c/       /c  a  c/p     p/       /p     p/xx xx x", "       /   a   /  aka  /   a   /       /       /   k   /xx xx x"], // fireworks
  [0x083f22, "000111", "  aaa  / akaka /aaaaaaa/ooooooo/bbbbbbb/ppppppp/aaaaaaa/ aaaaa ", "  aaa  / akaka /aaaaaaa/       /ooooooo/bbbbbbb/ppppppp/aaaaaaa/ aaaaa "], // lunch
  [0x003a58, "01", "     c /  aaa  /aaaaxa /aaaaaaa/a aaa  /  c    /       /o  o  o", "  c    /  aaa  /a aaxa /aaaaaaa/aaaaa  /     c /       / oo  oo"], // a fish
], CAT = 1, DOOM = 3
const GAME = "RRRRRRRDDDLLLLDLLLUUUU" // the way round its screen
const SPEED = 23 // pixels a second at most, so never over 2 in a step of 80 ms
const LONG = 9 // the body, from the neck under the head to the tip of the tail

type Point = [number, number]
const { PI, abs, asin, atan2, cos, floor, hypot, max, min, round, sign, sin } = Math
const clamp = (n: number, lo = 0, hi = 1) => max(lo, min(hi, n))
const ease = (n: number) => clamp(n) ** 2 * (3 - 2 * clamp(n))
/** From 0 to 1 at a and back to 0 at b, each within s. */
const span = (k: number, a: number, b: number, s = 0.1) => ease((k - a) / s) * ease((b - k) / s)
const near = (a: number, b: number, by: number) => a + clamp(b - a, -by, by)
const mix = (a: number, b: number, k: number) => [16, 8, 0].reduce((c, s) => c | (round(((a >> s) & 255) * (1 - k) + ((b >> s) & 255) * k) << s), 0)
/** Where the bookworm's head goes. */
const EATS: Point[] = [[5, 6], [5, 13], [7, 19], [13, 19], [14, 12], [14, 3], [9, 1]]
/** Small things that happen to him whatever he is at: seconds each. */
const HABITS: Record<string, number> = { hiccup: 2.8, sneeze: 2, yawn: 1.9, shiver: 0.9 }
/** The same n gives the same number from 0 to 1. */
const dice = (n: number) => { const s = sin(n * 12.9898 + 4.1) * 43758.5453; return s - floor(s) }

/** The dots of a drawing in the order he makes them: column by column, down and up. */
const strokes = (rows: string[], x = 0) => [...rows[0]].flatMap((_, i) => { const col = rows.flatMap((r, j): Point[] => (r[i] === "x" ? [[x + i, j]] : [])); return i % 2 ? col.reverse() : col })

/** Points at equal distances along a line with corners. */
function along(way: Point[]) {
  const gaps = way.slice(1).map((p, i) => hypot(p[0] - way[i][0], p[1] - way[i][1])), step = gaps.reduce((a, b) => a + b, 0) / (LONG - 1)
  const out: number[] = []
  let i = 0, done = 0
  for (let j = 0; j < LONG; j++) {
    while (i < gaps.length - 1 && done + gaps[i] < j * step) done += gaps[i++]
    const k = gaps[i] ? clamp((j * step - done) / gaps[i]) : 0
    out.push(way[i][0] + (way[i + 1][0] - way[i][0]) * k, way[i][1] + (way[i + 1][1] - way[i][1]) * k)
  }
  return out
}

/** x: where his head goes. once: comes now and then or as an answer, never out of the bag. props: things of its own all the same. asleep: no looking about. hand: his tail holds something.
 * gags, and wild ones for when he is wired: seconds each. whole: gags he ends before he leaves. live: one tick of it. draw: p from 0, away, to 1, in place. */
type Act = { mood?: Mood; once?: boolean; props?: boolean; asleep?: boolean; hand?: boolean; x?: number; gags: Record<string, number>; wild?: Record<string, number>; whole?: string[]; live(dt: number): void; draw(p: number): void }
type Bit = { x: number; y: number; vx: number; vy: number; fall: number; t: number; life: number; ink: number; ch: string }

export function createWorm(random: () => number = Math.random) {
  let px: number[] = [], text: Picture["text"] = [], bits: Bit[] = [], behind = false, deep = H
  let to: number[] = [], at: number[] = [], shape: number[] = [], blend = 1, gap = 0 // the head's corner, then the body from the neck to the tip of the tail: the pose, where he is, and with the swing of his tail
  let lid = 1, look = 1, down = 2, mouth = 0, eyes = 0, front = 0, smile = 0, face = { lid: 1, look: 1, down: 2, mouth: 0, eyes: 0, front: 0, smile: 0 } // as it is, and as it should be
  let time = 0, beat = 0, rate = 1, wide = 0, high = false, away = false, kind: Mood = "idle", quiet = 9, worked = 0, sick = false, tap = false
  let now = "sleep", next = "", walk = false, busy = false, t = 0, until = 30, set = 0 // set: the furniture, 0 away to 1 in place
  let gag = "", g = 0, play = false, seen = 0, rest = 3 // seen: what belongs to the gag, 0 to 1
  let foot = { x: 10, go: 0, u: 0, side: 1 }, blink = 3, twitch = 1, heat = 0
  let since = 9, swing = [0, 0], sway = [0, 0], wag = 4, dart = 2, glance = 5, fond = false, fright = 0, itch = 12, habit = "", q = 0, visit = 60 + 60 * random(), rare = 300 + 300 * random() // since: seconds since he last changed his mind
  const last: Record<string, string> = { idle: "sleep" }, bags: Record<string, string[]> = {}
  // What his things are doing
  let page = 1, turn = 2, leaf = 0, belt = 0, pace = 0, legs = 0, held = false, bar = 13, rod = 13, rep = 0, up = 0, line = 0, col = 0, flick = 1, slide = 0, clip = 0, coming = 1, age = 0, dream = 0, rolled = false, leap = 0, chalk = 0, doodle = 0, marks: { x: number; y: number; k: number; on: boolean }[] = []
  let track: Point[] = [], spot: Point = [0, 0], aim = 0, leg = 0, way: Point[] = [], soil: number[] = [], find = 0, found = 0, sunk = H // sunk: from this row down he is out of sight

  /** Out of a shuffled bag, so nothing comes twice before the others have had their turn. */
  const pick = (name: string, list: string[]) => {
    if (!bags[name]?.length) {
      const bag = (bags[name] = list.map((x) => [random(), x] as const).sort((a, b) => a[0] - b[0]).map(([, x]) => x))
      if (bag.length > 1 && bag.at(-1) === last[name]) bag.reverse()
    }
    return (last[name] = bags[name].pop()!)
  }
  const length = (name: string) => acts[now].gags[name] ?? acts[now].wild?.[name] ?? 1
  const during = (name: string) => (play && gag === name ? clamp(g / length(name), 0.001) : 0)
  const shown = (name: string) => (gag === name ? ease(seen) : 0)
  const reached = (name: string) => (gag === name ? clamp(g / length(name)) : 0) // like during, but it stays when the gag is over or cut short

  // ---- drawing
  const free = (x: number, y: number) => x >= 0 && x < W && y >= 0 && y < H
  const dot = (x: number, y: number, c: number, k = 1) => {
    x = round(x); y = round(y)
    if (k > 0 && y < deep && free(x, y) && !(behind && px[y * W + x])) px[y * W + x] = k < 1 ? mix(px[y * W + x], c, k) : c
  }
  const block = (x: number, y: number, w: number, h: number, c: number, k = 1) => { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) dot(x + i, y + j, c, k) }
  const art = (x: number, y: number, rows: string[], k = 1) => rows.forEach((r, j) => [...r].forEach((c, i) => c !== " " && dot(x + i, y + j, INK[c], k)))
  const say = (ch: string, x: number, y: number, k: number) => {
    x = round(x); y = floor(y / 2)
    if (k > 0 && [2 * y, 2 * y + 1].every((y) => free(x, y) && ((px[y * W + x] >> 8) & 255) < 176)) text.push({ x, y, ch, fg: mix(0, LIGHT, clamp(k)) }) // over his things, never over him
  }
  const bit = (x: number, y: number, vx: number, vy: number, life: number, ink: number, fall = 0, ch = "") => { if (bits.length < 30) bits.push({ x, y, vx, vy, fall, t: 0, life, ink, ch }) }
  const often = (n: number, dt: number) => random() < n * dt // n times a second

  // ---- poses
  /** The head, then corners for the body to lie along, from the neck to the tip of the tail. */
  const stand = (x: number, y: number, ...way: Point[]) => { to = [x, y, ...along([[x + 2, y + 3], ...way])] }
  /** Flat on the belly at height y, with an arch h in the back. side: where the tail is, -1 left. */
  const lie = (x: number, y = 14, h = 0, side = foot.side) => {
    const tail = side * (LONG - 1.1 * h)
    to = [x, y - 3 - h * 0.35]
    for (let i = 0; i < LONG; i++) { const u = i / (LONG - 1); to.push(x + 2 + tail * u, y - h * sin(PI * clamp((u - 0.2) / 0.8))) }
  }

  /** Reared up by h where he is, his tail where there is room. */
  const rear = (h: number, lean = 0, x = foot.x) => {
    stand(x + lean, 11 - h, [x + 2 - lean * 0.4, 14 - h / 9], [x + 2 + foot.side * 2, 14], [x + 2 + foot.side * (8 - h / 2), 14])
  }
  /** Asleep, unless there is work: then he wakes with a start. */
  const doze = () => {
    face.lid = busy || !next ? 1 : 0; face.look = foot.side > 0 ? 1 : 2
    if (wide > 0.5) { face.lid = 0; face.down = 1 }
    if (next && acts[next].mood !== "idle") { const k = span(since, 0, 0.65, 0.16); lift(2.5 * k); to[1] -= 2 * k; face.eyes = k; face.mouth = k }
  }
  const gasp = (x = 2, y = -7) => say("!", shape[0] + x, max(0, shape[1] + y), fright * ease(set * 3))
  const snore = (dt: number, y = 10, off = 0) => { if (busy && often(1, dt) && !bits.some((x) => x.ch && x.t < 0.8)) bit(at[0] + (foot.side > 0 ? -2 - off : 6.6 + off), y, foot.side * -1.4, -2.8, min(3, y / 3), LIGHT, 0, "z") }
  /** His head goes to x, y, and his body follows in its track. */
  const crawl = (x: number, y: number) => {
    track.unshift([x + 2, y + 1.5]); to = [x, y]
    let i = 0, done = 0
    for (let j = 0; j < LONG; j++) {
      const want = 1.4 + 1.1 * j, far = () => hypot(track[i + 1][0] - track[i][0], track[i + 1][1] - track[i][1])
      while (i < track.length - 2 && done + far() < want) { done += far(); i++ }
      const k = clamp((want - done) / (far() || 1))
      to.push(track[i][0] + (track[i + 1][0] - track[i][0]) * k, track[i][1] + (track[i + 1][1] - track[i][1]) * k)
    }
    track.length = min(track.length, i + 4)
  }
  /** The track he lies in now, so that crawling starts from there. */
  const here = () => { track = [[at[0] + 2, at[1] + 1.5]]; for (let i = 2; i < at.length; i += 2) track.push([at[i], at[i + 1]]) }
  /** His head steers for a place at v pixels a second, turning no faster than he can. true: he is there. */
  const steer = (x: number, y: number, v: number, dt: number) => {
    const goal = atan2(y - spot[1], x - spot[0]), off = atan2(sin(goal - aim), cos(goal - aim)), far = hypot(x - spot[0], y - spot[1])
    aim += clamp(off, -7 * dt * v / 11, 7 * dt * v / 11); spot = [spot[0] + cos(aim) * min(far, v * dt), spot[1] + sin(aim) * min(far, v * dt)]
    crawl(...spot)
    return far < 1.6
  }
  const lift = (h: number) => { for (let i = 1; i < to.length; i += 2) to[i] -= h }

  const acts: Record<string, Act> = {
    read: {
      mood: "thinking", x: 10, gags: { scratch: 2.8, idea: 3.2, moth: 5, doze: 3.8, eat: 6 }, wild: { storm: 3.5 }, whole: ["eat"],
      live(dt) {
        const s = during("scratch"), i = during("idea"), m = during("moth"), z = during("doze"), w = during("storm")
        page = min(1, page + dt * rate / 0.8)
        if (busy && page === 1 && !z && !s && !during("eat") && (turn -= dt * rate * (w ? 9 : 1)) < 0) { page = 0; leaf++; turn = 2.5 + 2 * random() }
        if (w && often(5, dt)) bit(w % 0.2 < 0.1 ? 8 : 17, 8, 9 * (random() - 0.5), -10 - 4 * random(), 1.4, 0, 13, "page")
        const nod = sin(beat * 1.7) > 0.4 ? 1 : 0, swish = 1.4 * ease(sin(beat * 0.9) * 4 - 3)
        if (s) stand(10, 5, [8.5, 11], [6, 10], [7, 6 + sin(g * 26)])
        else stand(10, i ? 4 - 2 * span(i, 0.25, 0.45) : 4 - nod + (4 + nod) * span(z, 0.1, 0.72, 0.4), [11, 10], [3, 14 - swish])
        face.down = 3; face.look = (beat * 0.6) % 1 < 0.5 ? 1 : 2
        if (s) { face.down = 1; face.look = 2 }
        if (i) { face.down = i < 0.7 ? 1 : 3; face.look = 2; face.eyes = span(i, 0.24, 0.5, 0.05); face.mouth = face.eyes }
        if (m) { face.look = mothX() > 18 ? 2 : 1; face.down = m > 0.35 ? 1 : 2 }
        if (z) { face.lid = z < 0.7 ? ease(z * 5) : 0; face.eyes = span(z, 0.72, 0.95, 0.05); if (z > 0.7) face.down = 2 }
        // The bookworm: up on the edge of the book, down through the left page, out of the right one, and back behind it.
        const e = during("eat")
        if (!e) { sunk = H; leg = -1 }
        else if (leg < 0) { stand(6, 2, [9, 6], [17, 7]); face.down = 3; if (e > 0.12 && gap < 0.5) { leg = 0; here(); spot = [at[0], at[1]]; aim = PI * 0.6 } }
        else if (leg < EATS.length) {
          sunk = 12; g = min(g, 5) // he has to be out before it ends
          if (steer(...EATS[leg], abs(spot[1] - 10) < 4 ? 10.5 : 12.5 * (1 + 0.5 * wide) * (next ? 1.6 : 1), dt)) leg++
          face.down = leg > 4 ? 2 : 3; face.mouth = sin(time * 22) > 0 ? 1 : 0
          if (abs(at[1] - 8) < 2.5 && often(12, dt)) bit(at[0] + 6 * random(), 11, 9 * (random() - 0.5), -8, 0.7, LOW, 26)
          if (at[1] > 12 && often(9, dt)) bit(at[0] + 3 + 3 * random(), 8, 8 * (random() - 0.5), -7, 0.7, LOW, 24)
        } else { sunk = H; stand(9, 1, [12, 6], [18, 7]); face.front = 1; face.smile = 1; if (e < 0.9) g += dt }
      },
      draw(p) {
        const w = round(7 * ease(p * 1.1 - 0.1)), sink = round(7 * (1 - ease(p * 1.4))), fold = mix(LOW, FRAME, 0.6), x = (side: number, i: number) => side < 0 ? 12 - i : 13 + i
        const eaten = shown("eat"), over = eaten > 0 && leg >= 0 && leg < EATS.length
        if (!over) him()
        for (const s of [-1, 1]) for (let i = 0; i <= w; i++) {
          const n = 2 * (s < 0 && page < 1 ? leaf - 1 : leaf) + s // a turned page covers the old text before the new one shows
          for (let y = [14, 10, 9, 9, 9, 9, 9, 10][i]; y < 16; y++) {
            const word = (y === 11 || y === 13) && i > 2 && i < 7 && (s < 0 ? 6 - i : i - 3) < 1.6 + 3 * dice(n * 3 + y)
            dot(x(s, i), y + sink, i === w || y === 15 ? FRAME : word || !i ? DIM : i === 1 ? fold : LOW)
          }
        }
        if (page < 1) {
          const a = PI * ease(page), n = 0.91 * w * cos(a), high = 3 * sin(a), wide = round(abs(n))
          for (let i = wide ? 1 : 0; i <= wide; i++) for (let y = (i < 2 ? 10 : 9) - high * i / max(1, wide); y < 14.5 - high * i / max(1, wide); y++) dot(x(n, i), y + sink, i === wide ? mix(LOW, LIGHT, 0.3) : i < 2 ? fold : mix(LOW, FRAME, 0.4 * sin(a)))
        }
        if (eaten) for (const [x, k] of [[5, leg > 0 || !play ? 1 : 0], [14, leg > 3 || !play ? 1 : 0]]) { block(x + (x < 9 ? 1 : 0), 12, 5, 1, 0, k * eaten); block(x + 1, 11, 4, 1, 0, k * eaten); block(x + 1, 13, 4, 1, 0, k * eaten) }
        if (over) him()
        say("?", 18, 5, span(reached("scratch"), 0.1, 1, 0.15) * shown("scratch")); say("!", 18, 5, span(reached("doze"), 0.74, 1, 0.11) * shown("doze"))
        const lamp = shown("idea"), lit = span(reached("idea"), 0.2, 0.97, 0.13) * lamp
        if (lamp) {
          art(18, 2, ["ooo", "ooo", " r "], lamp * 0.5); art(18, 2, ["aaa", "awa"], lit)
          for (const [x, y] of [[16, 2], [22, 2], [19, 0], [17, 1], [21, 1], [21, 5]]) dot(x, y, AMBER, lit * (0.35 + 0.25 * sin(time * 9 + x)))
        }
        if (shown("moth")) { const x = mothX(), y = 10 - 11 * ease(g / 5) + sin(g * 5), f = sin(g * 24) > 0 ? 1 : 0; for (const s of [-1, 0, 1]) dot(x + s, y - (s ? f : 0), WHITE, shown("moth") * (s ? 0.75 : 0.4)) }
      },
    },
    run: {
      mood: "doing", x: 10, gags: { sprint: 3.4, stumble: 2.2, wipe: 2, ride: 4.6 }, wild: { smoke: 4 },
      live(dt) {
        const k = span(during("sprint"), 0, 1, 0.25), s = during("stumble"), w = during("wipe"), f = span(during("smoke"), 0, 1, 0.2), r = during("ride")
        pace = near(pace, busy ? (1 + 0.5 * wide) * (1 + 0.35 * k + 0.2 * f) : 0, dt * 2)
        belt += dt * pace * 12; legs += dt * pace * 2.2; heat = max(heat, f * 0.4)
        const h = 1.35 * min(1, pace) * (1 - cos(legs * 2 * PI)), y = 14 - 3 * ease(set * 2)
        lie(10 - 0.4 * h + 3 * k - 4 * span(s, 0, 0.75, 0.3), y, s ? max(h, 3 * span(s, 0, 0.75, 0.3)) : h, -1)
        if (w) { const x = 10 + 6 * span(w, 0.35, 0.7, 0.2); stand(10, y - 3, [9, y], [6, y - 1], [7, y - 5], [x - 1, y - 6]) }
        if (r) lie(r < 0.62 ? 10 - 10 * ease((r - 0.12) / 0.5) ** 1.3 : 10 * ease((r - 0.68) / 0.3), y, r < 0.62 ? 0.6 : h, -1) // the belt takes him to the wall, and he runs back
        face.look = 2; face.mouth = pace > 0.6 && legs % 1 < 0.5 && !(r && r < 0.62) ? 0.8 : 0
        if (r && r < 0.75) { face.lid = r < 0.6 ? 1 : 0; face.eyes = span(r, 0.6, 0.8, 0.04) }
        if (s) { face.eyes = span(s, 0.05, 0.8, 0.1); face.mouth = face.eyes }
        if (w) { face.lid = 1; face.mouth = 0 }
        if (pace > 0.8 && often(0.8 + 5 * k + (w > 0.4 ? 8 : 0), dt)) bit(at[0] + 1 + 3 * random(), at[1] - 1, -5 - 5 * random(), -7, 0.7, mix(0, WHITE, 0.8), 22)
        if (f && often(5, dt)) bit(5 + 15 * random() ** 2, 12, -1 - random(), -4 - 3 * random(), 1.5, 0, 0, "puff")
      },
      draw(p) {
        const y = 16 - round(3 * ease(p * 2)), top = y - round(9 * ease(p * 1.4 - 0.4)), hot = shown("smoke") * 0.6, mark = (i: number) => (((i + floor(belt)) % 5) + 5) % 5 === 0
        for (let i = 0; i < 22; i++) { dot(2 + i, y, mix(mark(i) ? DIM : FRAME, AMBER, hot * (mark(i) ? 1 : 0.2))); if (y < 14) dot(2 + i, y + 2, mark(-i) ? DIM : FRAME) }
        dot(2, y + 1, FRAME); dot(23, y + 1, FRAME)
        if (top < y) {
          block(22, top, 1, y - top, FRAME); block(20, top - 1, 4, 2, FRAME); block(19, top + 2, 3, 1, FRAME)
          dot(21, top - 1, mix(LOW, AMBER, shown("sprint") * (0.5 + 0.5 * sin(time * 14)))); dot(22, top - 1, mix(DIM, WHITE, sin(time * 3) > 0 ? 0.8 : 0.1))
        }
        him()
      },
    },
    lift: {
      mood: "doing", x: 16, hand: true, gags: { shaky: 3.4, proud: 3.4, heavy: 5, drop: 1.4, feather: 4.4 }, wild: { twin: 5 },
      live(dt) {
        const s = during("shaky"), p = during("proud"), h = during("heavy"), w = during("twin")
        if (!busy || (during("drop") > 0.15 && up < 0.1)) { if (held) bar = shape[19] - 1; held = false }
        else if (!held && gap < 1 && bar > 12.9 && t > 0.7) { held = true; blend = 0; rep = 0; up = 0 }
        if (held) rep += dt * rate / 2.8
        const c = rep % 1, goal = !held ? 0 : p ? 1 : s ? 0.45 + 0.55 * ease((s - 0.6) * 6) : h ? span(h, 0.2, 0.9, 0.25) : during("drop") ? 0 : during("feather") ? 0.6 + 0.4 * ease(fly() / 2) : w ? 0.9 + 0.1 * sin(time * 9) : span(c, 0.02, 0.8, 0.3)
        up = near(up, goal, dt * rate * (h ? 1 : 2.2))
        const strain = (s && s < 0.7) || (h && up > 0.05 && up < 0.98) ? 1 : 0, shake = strain * 0.7 * sin(time * 40)
        if (held) stand(16, 11 - (w && sin(time * 9) < 0 ? 1 : 0), [13 + 1.5 * up, 14], [11.5 + 1.5 * up, 12.5], [13, 10 - 4 * up + shake])
        else lie(16, 14, 3.6, -1)
        if (!held) bar = near(bar, 13, dt * 16)
        face.look = 2; face.down = up > 0.5 ? 1 : 2; face.lid = strain || (up > 0.08 && up < 0.92 && !p) ? 1 : 0; face.mouth = strain * 0.6
        if (strain && often(5, dt)) bit(at[0] + 5 * random(), at[1] - 1, 6 * (random() - 0.5), -6, 0.6, mix(0, WHITE, 0.8), 22)
        if (p) { face.lid = 0; face.down = 2; face.mouth = span(p, 0.4, 0.9) }
        if (w) face.mouth = 0.6
        if (during("feather")) { face.lid = 0; face.down = 1; face.eyes = span(during("feather"), 0.12, 0.9, 0.06); face.mouth = face.eyes }
      },
      draw(p) {
        const x = held ? round(shape[18]) : 13, y = round(rod), n = round(8 * ease(p * 1.4)), disc = round(5 * ease(p * 1.5 - 0.5)), big = shown("heavy") * p, lean = shown("shaky") * sin(time * 9)
        const sag = (i: number) => round(3 * big * up * (abs(i) / 9) ** 1.5) // a heavy bar bends
        for (let i = -n; i <= n && n; i++) dot(x + i, y + sag(i) + lean * i / 9, LOW)
        const plate = (x: number, y: number, w: number, h: number, c: number) => h > 0 && block(x, y - floor(h / 2), w, h, c)
        for (const o of [-1, 1]) {
          const e = x + o * (n - 1), tilt = y + round(lean * o * 0.9) + sag(9)
          plate(min(e, e + o), tilt, 2, disc + 2 * round(big), FRAME); plate(e + 2 * o, tilt, 1, disc - 2, DIM); plate(e - o, tilt, 1, round(7 * big), FRAME)
        }
        him()
        const hx = round(shape[0]), hy = round(shape[1]), cool = shown("proud"), two = shown("twin")
        if (cool) {
          art(hx, hy + 1 - round(8 * (1 - ease(g / 0.9))), SHADES, cool)
          for (const [i, j] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) dot(x + 8 + i, y - 2 + j, WHITE, span((g * 0.7) % 1, 0.3, 0.6, 0.15) * (i || j ? 0.4 : 0.9) * cool)
        }
        if (two) { const r = round(4 * two); block(hx + 3 - r, hy - 1, 2 * r + 1, 1, LOW); if (r > 2) for (const e of [hx + 3 - r, hx + 3 + r]) block(e, hy - 2, 1, 3, FRAME) }
      },
    },
    type: {
      mood: "doing", x: 2, hand: true, gags: { fury: 3, sip: 4, bug: 4, snake: 6.5 }, wild: { fire: 4 },
      live(dt) {
        const f = during("fury"), c = during("sip"), b = during("bug"), s = during("snake"), w = during("fire"), fast = f || w ? 1 : 0
        const on = busy && !c && !b && (fast || beat % 2.4 < 1.1 + 1.6 * dice(floor(beat / 2.4))), tap = on && !s ? abs(sin(beat * (fast ? 26 : 19))) : 0
        if (on && !s) col += dt * rate * (fast ? 22 : 9)
        if (col > 9) { col = 0; line++ }
        stand(2, 7, [4, 13], [5, 14], [8, 14], [9.8 + (on ? 1.6 * dice(floor(beat * 5)) : 0), 12.6 - 1.3 * tap])
        face.look = 2; face.down = on ? 3 : 2
        if (fast) { face.down = 2; face.mouth = 0.7; if (often(8, dt)) bit(11 + 6 * random(), 13, 8 * (random() - 0.5), -9, 0.5, random() < 0.5 ? WHITE : LOW, 20) }
        if (w && often(4, dt)) bit(13, 4 + 6 * random(), -2 - 2 * random(), -3 - 2 * random(), 1.5, 0, 0, "puff")
        if (c) { const lift = span(c, 0.25, 0.8, 0.12); stand(2, 7, [4, 13], [5, 14], [7, 13.5 - 1.2 * lift], [8, 13 - 1.8 * lift]); face.down = 2; face.look = 2; face.lid = span(c, 0.35, 0.75, 0.05) }
        if (b) {
          const slap = max(span(b, 0.5, 0.6, 0.05), span(b, 0.66, 0.76, 0.05))
          stand(2 - span(b, 0.05, 0.4), 7, [4, 13], [5, 14], [7.4, 13 - 2 * slap], [9.6 + 1.6 * slap, 12.6 - 4 * slap])
          face.eyes = span(b, 0.04, 0.45); face.mouth = face.eyes; face.lid = slap; face.down = 2; face.look = 2
        }
        if (s) { face.down = 2; face.look = 2; face.mouth = 0.5 }
      },
      draw(p) {
        const b = during("bug"), shake = (b > 0.55 && b < 0.62) || (b > 0.71 && b < 0.78) || (during("fire") && sin(time * 45) > 0.6) ? 1 : 0, x = 13 - shake, y = 4 + round(13 * (1 - (p + ease(p)) / 2))
        block(x, y - 1, 12, 9, FRAME); block(x + 1, y, 10, 7, 0); block(18, y + 8, 2, 1, DIM); block(16, y + 9, 6, 1, DIM)
        const alarm = shown("bug") * (1 - ease((reached("bug") - 0.76) * 6)), fun = shown("snake"), code = 1 - max(alarm, fun)
        for (let r = 0; r < 3; r++) {
          const n = line - 2 + r, from = x + 2 + floor(dice(n) * 3), len = 3 + floor(dice(n + 0.5) * 4)
          for (let i = 0; i < (r < 2 ? len : min(len, col)); i++) if (dice(n * 9 + i) > 0.18) dot(from + i, y + 1 + 2 * r, dice(n * 7 + floor(i / 2)) > 0.5 ? LOW : FRAME, code)
          if (r > 1) dot(from + min(len, floor(col)), y + 5, WHITE, code * (sin(time * 8) > 0 ? 0.8 : 0.2))
        }
        if (alarm) { block(x + 5, y + 1, 2, 3, AMBER, alarm); block(x + 5, y + 5, 2, 1, AMBER, alarm) }
        if (fun) {
          const cell = (n: number) => { let cx = 1, cy = 1; for (const m of GAME.slice(0, (n + GAME.length) % GAME.length)) { if (m === "R") cx++; if (m === "L") cx--; if (m === "D") cy++; if (m === "U") cy-- } return [x + 2 + cx, y + cy] }
          const head = floor(g * 8), ate = floor((head + 11) / 13)
          const [fx, fy] = cell(13 * ate + 2); dot(fx, fy, WHITE, fun * (0.6 + 0.3 * sin(time * 9)))
          for (let i = 0; i < min(8, 3 + ate); i++) { const [cx, cy] = cell(head - i); dot(cx, cy, LOW, fun * (i ? 0.75 : 1)) }
        }
        const k = round(11 * ease(p)); for (let i = 0; i < k; i++) { dot(19 - i, 15, FRAME); if (i % 2) dot(19 - i, 14, DIM) }
        him()
        const mug = shown("sip"), mx = round(shape[18]), my = round(shape[19])
        if (mug) { art(mx, my - round(3 * mug), MUG.slice(0, round(3 * mug))); for (const s of [0, 1]) dot(mx + 0.5 + s + 0.8 * sin(time * 4 + s), my - 4.5 - ((time * 2.5 + s) % 2), DIM, mug) }
      },
    },
    sleep: {
      mood: "idle", x: 10, asleep: true, gags: { bubble: 5, dream: 7, roll: 2 }, wild: { awake: 5 },
      live(dt) {
        const b = during("bubble"), r = during("roll"), a = during("awake")
        if (r > 0.3 && !rolled) foot.side = -foot.side
        rolled = r > 0.3
        lie(10, 14, 0.7 + 0.7 * sin(beat * 1.5) + 2 * span(r, 0.05, 0.6, 0.25)); to[1] = 11
        doze()
        if (b) face.lid = b > 0.88 && b < 0.97 ? 0.4 : 1
        if (a) { face.lid = 0; face.down = 1 }
        if (!during("dream") && !b) snore(dt)
      },
      draw(p) {
        him()
        const x = round(at[0]), y = round(at[1]), k = ease(p), s = foot.side > 0
        cap(k)
        const b = reached("bubble"), burst = ease((b - 0.88) * 12), n = round(6 * ease(b * 1.5) * (0.8 + 0.2 * sin(g * 3)) + burst), film = shown("bubble") * (1 - burst)
        for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
          const edge = (i % (n - 1) ? 0 : 1) + (j % (n - 1) ? 0 : 1), shine = n > 3 && i === n - 2 && j === n - 2
          if (edge < 2 || n < 3) dot(s ? x - 1 - i : x + 6 + i, y + min(4, 2 + floor(n / 2)) - j, shine ? WHITE : edge || n < 4 ? LOW : DIM, film * (shine || edge || n < 4 ? 1 : 0.5))
        }
        gasp()
        const c = shown("dream")
        if (c) {
          const cx = s ? 11 : 3
          dot(s ? 9 : 16, 8, FRAME, c); block(s ? 9 : 15, 6, 2, 1, FRAME, c); art(cx, 0, CLOUD, c); art(cx + 4 - (dream > 1 ? 1 : 0), 2, DREAMS[dream], c)
        }
      },
    },
    phone: {
      mood: "idle", x: 6, hand: true, gags: { like: 3.2, laugh: 3.4, shock: 3.4, nod: 4.4, empty: 4.6 }, wild: { hyper: 4 },
      live(dt) {
        const d = during("like"), l = during("laugh"), s = during("shock"), n = during("nod"), e = during("empty"), h = during("hyper")
        if (play && !g) { const want = l ? CAT : s ? DOOM : clip; flick = want === clip ? 0.6 : 0; if (!flick && !slide) coming = want } // what makes him laugh or gasp comes with a swipe
        if (busy && (!play || h || flick <= 0) && (flick -= dt * rate) < -0.9) flick = h || (!play && random() < 0.3) ? 0 : 0.7 + 0.9 * random() // bored, he swipes on at once
        // flick: the seconds he still watches. Below 0 he swipes: onto the screen, up it with the clip, then off and down again while the clip slides on.
        const u = busy ? max(0, -flick) : 0, on = ease(u / 0.12), off = ease((u - 0.48) / 0.36), rise = ease((u - 0.1) / 0.36) - off
        stand(6, 8, [9, 14], [12.5, 14], [16 + 2 * (on - off) - 1.5 * sin(PI * off), 11.5 - 6.5 * rise])
        if (busy && (h || slide || (u > 0.1 && u < 0.48))) slide = !h && u > 0.1 && u < 0.48 ? max(slide, 11.5 - at[19]) : slide + 26 * dt
        if (slide >= 13) { slide = age = 0; clip = coming; coming = +pick("clip", Object.keys(CLIPS)) }
        age += dt
        face.look = 2; face.down = u > 0 && u < 0.3 ? 2 : 1
        if (d) { const k = ease(d * 7) * ease((0.6 - d) * 7), hop = max(span(d, 0.2, 0.29, 0.045), span(d, 0.33, 0.42, 0.045)); stand(6, 8, [9, 14], [12.5, 14], [16 + 3 * k - hop, 11.5 - 3 * k - 2 * hop]); face.smile = span(d, 0.45, 1) }
        if (l > 0.3) { const k = span(l, 0.3, 1), j = 0.9 * sin(time * 26) * k; stand(6, 8 - max(0, j), [9, 14], [12.5, 14], [16, 11.5 + j]); face.lid = 1; face.mouth = 0.5 + 0.5 * sin(time * 26); face.down = 2 }
        if (s > 0.3) { const k = span(s, 0.3, 0.92, 0.06); stand(6 - 2 * k, 8 - k, [8, 14], [12, 14], [16 - 2 * k, 11.5 + 1.5 * k]); face.eyes = face.mouth = k; face.down = 2 }
        if (n) { const k = span(n, 0.12, 0.72, 0.3); stand(6, 8 + 2.4 * k, [9, 14], [12.5, 14], [16 - k, 11.5 + 2 * k]); face.lid = n < 0.72 ? ease(n * 2.4) : 0; face.eyes = span(n, 0.74, 0.97, 0.04) }
        if (e) { const j = abs(sin(time * 9)) * span(e, 0.34, 0.72, 0.06); stand(6, 8, [9, 14], [12.5, 14], [16 + 2.5 * j, 11.5 - 2 * j]); face.mouth = span(e, 0.1, 0.34); face.lid = span(e, 0.4, 0.7, 0.04) * 0.5; face.smile = span(e, 0.82, 1, 0.05) }
      },
      draw(p) {
        const y = 16 - round(15 * (p + ease(p)) / 2), flat = span(reached("empty"), 0.06, 0.8, 0.13) * shown("empty"), d = reached("like")
        block(16, y, 10, 15, FRAME); block(17, y + 1, 8, 13, 0)
        for (let j = 0; j < 12; j++) {
          const v = j + floor(slide), [back, order, ...shots] = CLIPS[v < 13 ? clip : coming], rows = shots[+order[busy ? floor(time * 6) % order.length : 0]].split("/"), row = rows[v % 13 - 5 + (rows.length >> 1)]
          if (v !== 12) for (let i = 0; i < 8; i++) dot(17 + i, y + 1 + j, INK[row?.[i] ?? " "] ?? back, 1 - flat) // a black line between two clips
        }
        dot(24, y + 6, INK.p, 1 - flat); dot(24, y + 8, INK.k, 1 - flat); dot(24, y + 10, INK.k, 1 - flat) // like, comment, share
        block(17, y + 11, 3, 1, INK.k, 1 - flat); block(17, y + 12, 5, 1, INK.k, 0.6 * (1 - flat))
        for (let i = 0; i < 8; i++) dot(17 + i, y + 13, i < age * 3 % 8 ? INK.k : DIM, 1 - flat)
        if (flat) art(19, y + 4, [" kk ", "kkkk", "k  k", "k  k", "kppk", "kkkk"], flat)
        him()
        if (d > 0.4) { const k = shown("like") * (1 - ease((d - 0.75) * 5)), rows = [["p"], ["p p", "ppp", " p "], [" p p ", "ppppp", "ppppp", " ppp ", "  p  "]][min(2, floor((d - 0.4) * 24))]; art(21 - (rows[0].length >> 1), 7 - (rows.length >> 1) - 9 * ease((d - 0.55) * 2.4), rows, k) }
        say("!", 8, 3, max(span(reached("nod"), 0.74, 1, 0.1) * shown("nod"), span(reached("shock"), 0.32, 0.95, 0.1) * shown("shock")))
      },
    },
    // The box fills with earth: he tunnels through it and brings something up.
    dig: {
      mood: "doing", x: 7, gags: {},
      live(dt) {
        const y = 14 - 9 * ease(set), v = 10 * rate
        if (!busy) { if (next) lie(at[0], 14); else lie(7, y, 0, -1); leg = -1; found = near(found, 0, dt * 3); return }
        for (let i = 0; i < soil.length; i++) soil[i] = min(1, soil[i] + dt / 3)
        const clear = (x: number, y: number, w: number, h: number) => { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) if (free(x + i, y + j) && !((i % (w - 1)) + (j % (h - 1)) === 0)) soil[(y + j) * W + x + i] = max(0, soil[(y + j) * W + x + i] - dt * 14) }
        clear(round(at[0]) - 1, round(at[1]) - 1, 8, 7); for (let i = 2; i < at.length; i += 2) clear(round(at[i]) - 1, round(at[i + 1]) - 1, 4, 4)
        face.look = 2
        if (leg < 0) { // on the grass, with what he found
          lie(7, 5, 0.6, -1)
          if ((page += dt * rate) > (found ? 3.4 : 1.4)) { leg = 0; here(); spot = [at[0], at[1]]; aim = 0.3; way = [[14, 5], [17 + 4 * random(), 9], [12, 11], [4 + 3 * random(), 10.5], [1, 7], [7, 2]]; find = (find + 1 + floor(random() * (FINDS.length - 1))) % FINDS.length }
          else if (page > 1.6) { face.front = 1; face.smile = 1 }
          found = near(found, page > 2.9 ? 0 : found, dt * 3)
        } else {
          if (steer(...way[leg], v, dt) && ++leg === way.length) { leg = -1; page = 0; found = 0.01 }
          face.down = 2; face.lid = leg && leg < 5 ? 0.3 : 0; face.look = cos(aim) > 0 ? 2 : 1
          if (at[1] > 3 && at[1] < 7 && often(14, dt)) bit(at[0] + 6 * random(), 6, 12 * (random() - 0.5), -9, 0.9, random() < 0.5 ? FRAME : DIM, 28)
        }
        if (leg < 0 && found && page < 2.9) found = min(1, found + dt * 3)
      },
      draw(p) {
        const top = 16 - round(9 * ease(p))
        for (let y = top; y < H; y++) for (let x = 0; x < W; x++) { const d = y - top; dot(x, y, d ? (dice(x * 7 + d * 31) > 0.86 ? DIM : EARTH) : dice(x) > 0.6 ? LOW : FRAME, soil[(d + 7) * W + x] ?? 1) }
        him()
        const f = FINDS[find]
        if (found) art(16, 7 - round(f.length * ease(found)), f.slice(0, round(f.length * ease(found))), ease(found))
      },
    },
    // A trampoline: higher and higher, until his head sticks in the ceiling.
    bounce: {
      mood: "doing", x: 10, gags: { stuck: 4, ball: 5 },
      live(dt) {
        const s = during("stuck"), quick = 1 + 0.3 * wide
        if (s && s < 0.75) leap = floor(leap) + 0.6
        else if (busy || (leap % 1 > 0.2 && set > 0.3)) leap += dt * quick / 1.6
        const u = leap % 1, air = clamp((u - 0.2) / 0.8), high = (busy ? 4 : 2) * (7 / quick) * air * (1 - air) * clamp((floor(leap) + 1) / 3), lag = (air - 0.5) * (u > 0.2 ? 1 : 0)
        lie(10, 14 - 4 * ease(set * 1.4) + dip() - high, 1.6 + dip(), -1)
        for (let i = 0; i < LONG; i++) to[3 + 2 * i] -= 5 * lag * (i / 8) ** 2 // his tail hangs behind, up and down
        face.look = 2; face.down = high > 4 ? 1 : 3; face.mouth = high > 2 ? 1 : 0; face.eyes = high > 6 ? 1 : 0
        if (s) {
          const k = ease(s * 6) * (s < 0.75 ? 1 : 0), w = sin(time * 13) * span(s, 0.25, 0.75, 0.06)
          if (k) stand(10, 10 - 12 * k, [12 + 2 * w, 13 - 7.5 * k], [12 - 2.6 * w, 14 - 6 * k], [12 + 2 * w, 14 - 4.6 * k])
          face.eyes = 1; face.mouth = 0.5 + 0.5 * w; face.down = 3
          if (s > 0.12 && s < 0.7 && often(6, dt)) bit(9 + 8 * random(), 0, 5 * (random() - 0.5), 2, 0.9, FRAME, 20)
        }
      },
      draw(p) {
        const y = 16 - round(4 * ease(p * 1.4)), b = shown("ball"), n = (leap + 0.45) % 1, d = dip()
        for (let i = 0; i < 17; i++) dot(5 + i, y + round(d * (1 - ((i - 8) / 8) ** 2)), i % 16 && i % 4 ? FRAME : LOW)
        for (const x of [6, 20]) block(x, y + 1, 1, 15 - y, FRAME)
        block(7, y + 3, 13, 1, DIM)
        if (shape[1] < -0.6) for (const [i, j] of [[8, 0], [9, 0], [16, 0], [17, 0], [8, 1], [17, 1], [18, 0]]) dot(i, j, FRAME, ease(-shape[1] - 0.6)) // the hole he made
        if (b) { const by = y - 3 - 9 * 4 * n * (1 - n); art(18, by, ["oo", "oo"], b); dot(18, by, WHITE, b) }
        him()
      },
    },
    // A blackboard, and his tail for a chalk.
    board: {
      mood: "thinking", x: 2, hand: true, gags: {},
      live(dt) {
        if (busy) chalk += dt * rate
        const all = strokes(CHALK[doodle]), sum = !doodle, a = all.length / 8, two = strokes(TWO, 12), b = a + (sum ? 2.2 : 0), c = b + (sum ? 1 : 0), d = c + (sum ? two.length / 8 : 0), e = d + 2.2, f = e + 1.7
        let pen: Point | undefined
        const write = (dots: Point[], n: number) => { for (let i = 0; i <= n && i < dots.length; i++) { const [x, y] = dots[i]; if (!marks.some((m) => m.on && m.x === x && m.y === y)) marks.push({ x, y, k: 0, on: true }) } pen = dots[clamp(n, 0, dots.length - 1)] }
        const wipe = (from: number) => { for (const m of marks) if (m.x >= from) m.on = false }
        if (busy) {
          if (chalk < a) write(all, floor(chalk * 8))
          else if (chalk >= b && chalk < c) { pen = [13 + 1.4 * sin(chalk * 11), 2 + 2 * sin(chalk * 7)]; if (chalk > b + 0.4) wipe(12) }
          else if (chalk >= c && chalk < d) write(two, floor((chalk - c) * 8))
          else if (chalk >= e) { const x = 15 - 16 * ease((chalk - e - 0.2) / 1.5); pen = [clamp(x, 0, 14), 2 + 2 * sin(chalk * 12)]; wipe(x) }
          if (chalk > f) { chalk = 0; doodle = (doodle + 1 + floor(random() * 2)) % CHALK.length }
        }
        for (const m of marks) m.k = near(m.k, m.on ? 1 : 0, dt * 5)
        marks = marks.filter((m) => m.on || m.k)
        if (pen) { const x = clamp(pen[0] + 1.5, 0, 17); stand(x, 10, [x + 4, 13.5], [x + 7, 11], [9 + pen[0], 2.5 + pen[1]]); face.down = 1 }
        else stand(1, 9, [3, 13.5], [6, 14], [11, 14])
        face.look = 2
        if (sum && chalk >= a && chalk < b) { face.down = 1; face.mouth = 0.4 }
        if (chalk >= d && chalk < e) { const k = chalk < e - 1.5 ? 0 : 1; face.front = k; face.smile = k; face.down = k ? 2 : 1 }
      },
      draw(p) {
        const k = ease(p)
        block(7, 0, 19, 1, FRAME, k); block(7, 8, 19, 1, FRAME, k); block(7, 1, 1, 7, FRAME, k); block(25, 1, 1, 7, FRAME, k); block(8, 1, 17, 7, 0x002600, k)
        for (const m of marks) dot(9 + m.x, 2 + m.y, PALE, m.k * k)
        him()
        const a = strokes(CHALK[doodle]).length / 8
        if (!doodle) say("?", 10, 10, span(chalk, a + 0.9 + 0.6 * wide, a + 2.2, 0.3 * rate) * k)
      },
    },
    // A magnifying glass: one huge eye, on the trail of an ant.
    lens: {
      mood: "thinking", x: 7, hand: true, gags: { ant: 8 },
      live() {
        const a = during("ant"), x = 7 + 4 * sin(beat * 0.55) * (a ? 0.3 : 1), low = a ? span(a, 0.05, 0.5, 0.1) * 1.4 : 0
        stand(x, 5 + low + 0.5 * sin(beat * 1.7), [x + 1.6, 13.5], [x + 6, 14], [x + 11, 13.4])
        face.look = 1; face.down = a && a > 0.62 ? 1 : 2 + (low ? 1 : 0)
        if (a > 0.62) { face.mouth = 0.6; to[0] += 0.8 * sin(a * 60) }
      },
      draw(p) {
        him()
        const a = shown("ant"), n = reached("ant"), hx = round(shape[0]), hy = round(shape[1]), x = round(24 + (shape[0] - 18) * p), y = round(21 + (shape[1] - 18) * p) // up from below on his right
        for (let j = -4; j < 5; j++) for (let i = -4; i < 5; i++) { const d = hypot(i, j); behind = y + j > 12; if (d < 4.5) dot(x + i, y + j, d < 3.7 ? mix(PALE, LOW, 0.35 * lid) : i + j < -3 ? LOW : FRAME) }
        behind = false
        block(x - 1 + round(1.2 * sin(time * 1.9)), y - 1 + round(sin(time * 1.3)) + (lid > 0.5 ? 1 : 0), 3, lid > 0.5 ? 1 : 3, 0); dot(x - 2, y - 2, WHITE)
        block(x + 3, y + 4, 2, 1, FRAME); block(x + 4, y + 5, 2, 1, FRAME)
        if (a) {
          const on = span(n, 0.62, 0.99, 0.05), ant = ["ababa", sin(time * 22) > 0 ? "b b b" : " b b "]
          behind = true; art(25 - 13 * n / 0.5, 14, ant, a * ease((0.5 - n) * 12)); behind = false // it walks past him
          art(hx + 0.5 + sin(n * 40), hy - 2, ant, a * on); say("?", hx - 3, hy, a * on)
        }
      },
    },
    // Asleep in an apple, his bed and his breakfast.
    apple: {
      mood: "idle", x: 10, asleep: true, gags: { bite: 4.5, rock: 4 },
      live(dt) {
        const b = during("bite"), up = ease(set), tilt = 2 * sin(beat * 2.2) * span(during("rock"), 0, 1, 0.2), chew = span(b, 0.2, 0.8, 0.08)
        foot.side = 1
        stand(10 + 0.4 * tilt + 1.4 * chew, 11 - 2.6 * up + 0.45 * sin(beat * 1.5), [11 + tilt, 13], [15, 14], [15 + 6 * up, 14 - 1.5 * ease(sin(beat * 0.7) * 5 - 4)])
        doze()
        if (b) { face.lid = b > 0.12 && b < 0.84 ? 0.5 : 1; face.look = 2; face.down = 2; face.mouth = chew * (0.5 + 0.5 * sin(time * 15)); if (chew > 0.5 && often(6, dt)) bit(at[0] + 5, at[1] + 4, 5 * (random() - 0.3), -4, 0.7, LOW, 24) }
        else snore(dt, 6)
      },
      draw(p) {
        const y = 2 + round(14 * (1 - ease(p)))
        him(); art(5, y, APPLE); block(9, y + 6, 8, 5, 0x001800); block(10, y + 5, 6, 7, 0x001800); him(true); gasp()
      },
    },
    // Asleep like a bat.
    bat: {
      mood: "idle", x: 11, asleep: true, gags: { swing: 5, slip: 3 },
      live(dt) {
        const w = (0.7 + 2.6 * span(during("swing"), 0, 1, 0.25)) * sin(beat * 1.9), s = during("slip"), low = 2.5 * span(s, 0.3, 0.62, 0.1)
        if (next) { lie(11, 14, 1.5); if (acts[next].mood !== "idle") doze() }
        else {
          stand(11 + w, 7 + low + 0.4 * sin(beat * 1.5), [13 + 0.6 * w, 4 + low], [13, 0]); doze(); face.down = 3
          if (s > 0.32 && s < 0.8) { face.lid = 0; face.eyes = span(s, 0.34, 0.8, 0.05) } else snore(dt, 8, 5)
        }
      },
      draw(p) { him(); cap(ease(p), true); gasp(foot.side > 0 ? -3 : 8, 0) },
    },
    // Rare: the early bird. He ducks through the floor until it gives up.
    bird: {
      once: true, props: true, gags: {},
      live() {
        const under = ease((t - 1.6) * 2.6), peek = ease((t - 6) * 2), up = ease((t - 7.6) * 2)
        lie(foot.x + (t > 0.7 && t < 1.7 ? 0.7 * sin(time * 45) : 0), 14 + 6 * under - 3.6 * peek - 2.4 * up)
        for (let i = 0; i < LONG; i++) to[3 + 2 * i] = 14 + 5 * (ease((t - 1.65 - 0.07 * i) * 2.2) - ease((t - 7.6 - 0.07 * i) * 2)) // his tail last
        sunk = under && up < 1 ? H - 0.5 : H
        face.down = t < 6 ? 1 : 2; face.eyes = span(t, 0.5, 6, 0.1); face.mouth = face.eyes; face.look = peek && up < 0.5 ? (sin(t * 5) > 0 ? 1 : 2) : face.look; face.front = face.smile = up
        if (t > 8.9) until = 0
      },
      draw(p) {
        him()
        const y = -9 + p * (7 * ease(t / 0.9) + 10 * (span(t, 1.8, 3, 0.6) + span(t, 3, 4.2, 0.6)) + 3 * span(t, 4.1, 5.5, 0.4) - 8 * ease((t - 5.1) * 1.4)), x = clamp(round(foot.x) - 2, 0, W - 10)
        art(x, y, BIRD); say("?", x > 12 ? x - 2 : x + 12, 6, span(t, 4.3, 5.3, 0.25) * p)
      },
    },
    // Rare: a hook on a line. He pulls, and gets a boot.
    hook: {
      once: true, props: true, gags: {},
      live() {
        const s = foot.x > 13 ? -1 : 1, look = span(t, 1.3, 3.2, 0.3), pull = pulls(), scare = span(t, 5, 5.6, 0.2)
        rear(4 * ease(t * 2) - 3 * pull + 2 * scare, s * (2.4 * look * sin((t - 1.3) * 4.5) + 2 * span(t, 3.2, 4.9, 0.3)))
        face.look = s > 0 ? 2 : 1; face.down = t < 1.3 || (t > 4.6 && t < 5) ? 1 : 2; face.mouth = max(pull, scare); face.eyes = scare; face.front = face.smile = t > 6 ? 1 : 0
        if (t > 5.05 && t < 5.2) bit(hookX() + 5 * random(), 15, 8 * (random() - 0.5), -3, 0.8, 0, 0, "puff")
        if (t > 7.4) until = 0
      },
      draw(p) {
        const x = hookX(), y = -5 + p * (14 * ease(t / 1.5) + 2 * pulls() - 15 * ease((t - 5.3) * 1.2)), f = FINDS[4], fall = 17 - p * (17 - min(11, -6 + 23 * max(0, t - 4.4)) - 6 * ease((t - 6.6) * 1.5))
        for (let j = 0; j < y; j++) dot(x + 2, j, DIM)
        art(x, y, ["  g", "  g", "g g", " g "]); if (t > 4.4) art(x - 1, fall, f)
        him()
      },
    },
    // Wired: he trembles, then races a lap round the box.
    fit: {
      gags: {},
      live(dt) {
        const x = foot.x, dir = x < 10.5 ? 1 : -1, all = 10.7 * 2 * PI, s = clamp((t - 0.45) * 22.5, 0, all), start = asin((x - 10.5) / 11.6)
        /** His head and a point of his body after s pixels round the box, by the floor, a wall, the ceiling and the other wall. */
        const place = (s: number) => { const a = start + dir * s / 10.7, h = clamp(1.1 * sin(a), -1), v = clamp(1.1 * cos(a), -1); return [10.5 + 10.5 * h, 5.5 + 5.5 * v, 12.5 + 12.5 * h, 7 + 7 * v] }
        foot.side = -dir; heat = min(1, heat + dt * 6); face.mouth = 1; face.look = dir > 0 ? 2 : 1
        if (s) { to = place(s).slice(0, 2); for (let i = 0; i < LONG; i++) to.push(...place(s - i * 1.05 - 1).slice(2)) }
        else { lie(x + sign(sin(time * 60)) * 0.6, 14, 1.5 * ease(t * 2)); to[1] -= 1 }
        if (often(16, dt)) { const i = 2 * floor(1 + random() * LONG); bit(at[i] + 1, at[i + 1], 16 * (random() - 0.5), 12 * (random() - 0.5), 0.5, random() < 0.6 ? AMBER : WHITE) }
        if (s === all) until = 0
      },
      draw() { him() },
    },
    // The come-down: dizzy, a yawn, flat on the floor.
    slump: {
      gags: {},
      live() {
        const yawn = span(t, 1.5, 2.4, 0.25), flat = ease((t - 2.3) * 2)
        rear(3 - 3 * flat + yawn, 2.4 * sin(t * 5) * (1 - ease(t / 1.6)))
        face.look = sin(t * 6) > 0 ? 2 : 1; face.down = 2 + round(cos(t * 6)); face.lid = max(0.3, yawn, flat * 0.9); face.mouth = yawn
        if (t > 3.6) until = 0
      },
      draw() { him(); stars(span(t, 0.1, 1.5, 0.2)) },
    },
    // The end of a job: a nod after a short one, a party after a minute of work, and after ten he drops.
    nod: {
      mood: "idle", once: true, gags: {},
      live() {
        const k = span(t, 0, 2.1, 0.35)
        rear(4.5 * k - 2 * (span(t, 0.65, 1, 0.16) + span(t, 1.15, 1.5, 0.16)))
        face.front = k; face.smile = span(t, 0.5, 2, 0.2); face.lid = span(t, 0.7, 1.5, 0.1)
        if (t > 2.1) until = 0
      },
      draw() { him() },
    },
    cheer: {
      mood: "idle", once: true, gags: {},
      live(dt) {
        const n = t / 0.85, u = n % 1, on = t < 3.4, hop = on ? sin(PI * clamp((u - 0.25) / 0.75)) : 0, squat = on ? span(u, 0, 0.28, 0.13) : 0
        rear(on ? 5 - 2.5 * squat : 3 - 3 * ease((t - 3.4) * 2), on ? 1.6 * sin(n * PI) : 0); lift(4.5 * hop)
        face.front = 1; face.mouth = hop; face.smile = on ? 0 : 1; face.lid = hop > 0.5 ? 1 : 0
        if (t < 3 && often(14, dt)) bit(W * random(), 0, 4 * (random() - 0.5), 3 + 3 * random(), 2.2, [LOW, WHITE, AMBER, FRAME][floor(4 * random())], 3)
        if (t > 4) until = 0
      },
      draw() { him() },
    },
    drop: {
      mood: "idle", once: true, gags: {},
      live(dt) {
        const fall = ease((t - 1.7) * 3.2), bump = span(t, 2.02, 2.3, 0.13)
        rear(5 * (1 - fall) - 0.8 * (1 - fall) * sin(t * 9), (1 - fall) * 2 * sin(t * 3.4)); lift(bump * 1.5)
        face.lid = t > 1.4 ? 1 : 0.5; face.mouth = t < 1.7 ? 0.5 + 0.5 * sin(t * 9) : t < 3 ? 1 : 0; face.look = 1; face.front = 1
        if (t < 1.5 && often(5, dt)) bit(at[0] + 6 * random(), at[1], 5 * (random() - 0.5), -5, 0.6, mix(0, WHITE, 0.8), 22)
        if (t > 2 && t < 2.15) bit(at[0] + (random() < 0.5 ? -1 : 6), 14, 6 * (random() - 0.5), -2, 0.8, 0, 0, "puff")
        if (t > 3.4) go("sleep")
      },
      draw() { him(); stars(span(t, 1.9, 3.2, 0.2)) },
    },
    // A visit to the brain, whose tank stands behind the wall on his right.
    visit: {
      once: true, x: 19, gags: {},
      live() {
        if (sick) { // it is swollen: he would rather not touch it
          const k = span(t, 0.2, 4.4, 0.5), back = ease((t - 1.6) * 3)
          stand(19 - 3.5 * k * back + 0.4 * sin(time * 30) * k * back, 11 - 4 * k, [21 - 2 * k * back, 13.4], [17, 14], [12, 14])
          face.look = 2; face.eyes = k * back; face.mouth = 0.7 * k * back; face.down = 2
        } else {
          const k = ease((t - 0.2) * 2) * ease((4.9 - t) * 2), hit = max(span(t, 1.5, 1.86, 0.17), span(t, 2.05, 2.41, 0.17)), told = t > 3.6
          stand(19 + 2 * k, 11 - 4 * k, [21 - 1.5 * k, 13.5], [17 + 2.4 * k, 14], [12 + (13 - 2.6 * hit) * k, 14 - 1.2 * hit])
          face.look = 2; face.down = t > 2.6 ? 1 : 2; face.front = told ? 1 : 0; face.smile = told ? 1 : 0
          if (at[18] > 24.4 && away) { tap = true; away = false }
          if (at[18] < 23.6 && hit) away = true
        }
        if (t > 5) until = 0
      },
      draw() { him(); if (sick) { const u = (t * 0.8) % 1; dot(at[0] - 1, at[1] + 1 + 3 * u, WHITE, 0.7 * span(t, 1.8, 4.2, 0.3) * span(u, 0, 1, 0.3)) } },
    },
  }
  /** His nightcap, its tip on the side away from his tail. down: he hangs head first. */
  const cap = (k: number, down = false) => {
    const x = round(shape[0]), y = round(shape[1]), s = foot.side > 0, rows = [" ddd ", "ddddd"], tip = s ? ["d ", "dd", " w"] : [" d", "dd", "w "]
    art(x + (s ? 1 : 0), down ? y + 5 : y - 2, down ? rows.reverse() : rows, k); art(s ? x + 5 : x - 1, down ? y + 4 : y - 1, down ? tip.reverse() : tip, k)
  }
  const stars = (k: number) => { for (let i = 0; i < 3; i++) { const a = time * 5 + (i * 2 * PI) / 3; dot(shape[0] + 2.5 + 4 * cos(a), shape[1] - 1.5 + sin(a), WHITE, k * 0.8) } }
  const hookX = () => foot.x > 13 ? round(foot.x) - 6 : round(foot.x) + 10, pulls = () => max(span(t, 3.5, 3.8, 0.15), span(t, 3.9, 4.2, 0.15), span(t, 4.3, 4.6, 0.15))
  /** How high a bar light as a feather is over his tail. */
  const fly = () => { const f = reached("feather"); return 9 * shown("feather") * ease((f - 0.1) * 5) * (1 - ease((f - 0.42) * 2.1)) }
  /** How far he presses the mat down. */
  const dip = () => { const u = leap % 1; return u < 0.2 && floor(leap) ? 2 * sin(PI * u / 0.2) * clamp((floor(leap) + 1) / 3) : 0 }
  const mothX = () => 19 + 2.6 * sin(g * 1.9)

  /** Him, in his present shape. top: his head alone. */
  function him(top = false) {
    deep = sunk
    const part: number[] = Array(W * H).fill(-1), x = round(shape[0]), y = round(shape[1]), last = 2 * LONG
    for (let i = 0; i < LONG - 1; i++) for (let k = i ? 1 : 0; k < 3; k++) {
      const a = 2 + 2 * i, bx = round(shape[a] + (shape[a + 2] - shape[a]) * k / 2), by = round(shape[a + 1] + (shape[a + 3] - shape[a + 1]) * k / 2)
      const thin = i === LONG - 2 && k === 2 ? (shape[last] > shape[last - 2] + 0.3 ? 1 : 0) : -1 // the tail ends in a point
      for (let j = 0; j < 4; j++) { const cx = bx + (j & 1), cy = by + (j >> 1); if (j !== thin && cx >= 0 && cx < W && cy >= 0 && cy < H) part[cy * W + cx] = max(part[cy * W + cx], i) }
    }
    const is = (cx: number, cy: number) => cx >= 0 && cx < W && cy >= 0 && cy < H && part[cy * W + cx] >= 0
    const skin = (c: number, i: number) => heat > 0.02 ? mix(c, AMBER, heat * 0.8 * max(0, sin(time * 11 + i * 0.9)) ** 2) : c
    for (let cy = 0; cy < H; cy++) for (let cx = 0; cx < W; cx++) if (!top && is(cx, cy)) {
      const lit = !is(cx, cy - 1) || (!is(cx - 1, cy) && is(cx, cy + 1)), i = part[cy * W + cx]
      dot(cx, cy, skin(lit && i % 3 !== 0 ? LIGHT : BODY, i))
    }
    const c = round(look), r = round(down), pair = [round(look + (1 - look) * front), round(look + 2 + (2 - look) * front)] // face to face with you his eyes are wider apart
    HEAD.forEach((row, j) => [...row].forEach((m, i) => m !== " " && dot(x + i, y + j, skin((i === 1 || i === 2) && j === (r === 1 ? 0 : 1) ? LIGHT : BODY, -2 - i / 3))))
    const white = ease(max(eyes, wide))
    if (white > 0) for (const e of [1, 2, 4, 5]) for (const f of [1, 2, 3]) dot(x + e, y + f, WHITE, white)
    for (const e of pair) dot(x + (white > 0.5 && c === 1 && e === 3 ? 4 : e), y + r, mix(0, FRAME, lid))
    if (smile > 0) for (const e of [2, 3]) dot(x + e, y + min(3, r + 1), 0, smile * 0.85)
    if (mouth > 0) dot(x + c + 1, y + min(4, r + (white > 0.5 ? 2 : 1)), 0, mouth * 0.9)
    deep = H
  }

  /** He changes his mind: what he is at goes away first. */
  function go(name: string) { if (name !== (next || now)) { blend = 0; play = play && !!acts[now].whole?.includes(gag); habit = ""; since = 0; next = name === now ? "" : name } }

  /** What goes on in him whatever he is at. */
  function alive(dt: number) {
    const awake = !acts[now].asleep, idle = busy && !play && !seen && awake && !acts[now].once
    if ((blink -= dt) < 0) blink = random() < 0.25 ? 0.34 : 1.5 + 4 * random() // now and then twice
    if (blink < 0.12) face.lid = 1
    if (awake && !walk && to[1] > 1) to[1] -= 0.55 * ease(0.5 + 2 * sin(beat * 2))
    if (idle && !habit) {
      if ((dart -= dt) < 0) { face.look = 3 - face.look; face.down = 2; if (dart < -0.4) dart = 2 + 4 * random() }
      if ((glance -= dt) < 0) { if (sick) { face.look = 2; face.eyes = 0.8; to[0] -= 1.3 } else { face.front = 1; face.smile = fond ? 1 : 0 } face.down = 2; // over to the swollen brain, or at you
        if (glance < -1.4) { glance = 6 + 9 * random(); fond = random() < 0.5 } }
      if ((itch -= dt) < 0) { habit = pick("habit", Object.keys(HABITS)); q = 0; itch = 12 + 16 * random() }
    }
    if (habit) {
      const u = (q += dt), side = face.look > 1.5 ? 1 : -1
      if (habit === "hiccup") { const h = span(u % 0.95, 0.3, 0.56, 0.12); lift(1.2 * h); to[1] -= 1.5 * h; face.mouth = h; face.lid = 0; face.front = u > 0.9 && !h ? 1 : 0; face.down = 2 }
      if (habit === "sneeze") {
        const pull = ease(u / 0.9) * ease((1.15 - u) * 9), out = span(u, 1.12, 1.5, 0.1)
        to[1] += 1.6 * out - 1.8 * pull; to[0] += side * (1.6 * out - pull); face.lid = u > 0.5 && u < 1.5 ? 1 : 0; face.mouth = max(pull, out); face.down = 2
        if (u > 1.12 && u < 1.3) { bit(at[0] + (side > 0 ? 6 : -1), at[1] + 3, side * (8 + 9 * random()), 8 * (random() - 0.6), 0.6, mix(0, WHITE, 0.8), 9); if (now === "read") turn = 0 }
      }
      if (habit === "yawn") { const h = span(u, 0.1, 1.7, 0.4); to[1] -= 1.6 * h; face.lid = h; face.mouth = h; face.down = 2 }
      if (habit === "shiver") { const h = 0.7 * sin(time * 48) * span(u, 0, 0.9, 0.2); for (let i = 0; i < to.length; i += 2) to[i] += h; face.lid = 1 }
      if (q > HABITS[habit]) habit = ""
    }
    if ((wag -= dt) < 0) { wag = 2 + 5 * random(); if (!acts[now].hand && !walk) sway[1] -= 24 }
  }

  /** One tick. ms may be hours: moods and rests count up to 1 s of it, his rhythm 0.25 s, his movements 80 ms. */
  function tick(ms: number, mood: Mood, wired: boolean) {
    const long = min(ms, 1000) / 1000, mid = min(long, 0.25), dt = min(ms, 80) / 1000, before = kind
    time += dt; rate = 1 + wide; beat += mid * rate; since += dt; visit -= long; rare -= long
    // What is due. A flip between thinking and doing waits until his things have been out for 5 s, rest until the AI has been idle for 2.
    quiet = mood === "idle" ? quiet + long : 0
    if (quiet > 2) kind = "idle"
    else if (!quiet && (kind === "idle" || (!next && t > 7))) kind = mood
    if (kind !== "idle") worked += long
    const other = () => pick(kind, Object.keys(acts).filter((a) => acts[a].mood === kind && !acts[a].once))
    if (wired !== high) { high = wired; go(wired ? "fit" : "slump") }
    else if (kind === "idle" && before !== "idle" && worked > 8 && acts[next || now].mood) go(worked < 60 ? "nod" : worked < 600 ? "cheer" : "drop")
    else if ((acts[next || now].mood ?? kind) !== kind) { until = t + 21 + 19 * random(); go(acts[now].mood === kind && next ? now : other()) }
    else if (!next && t > until) {
      until = t + 21 + 19 * random()
      const extra = rare < 0 ? pick("rare", ["bird", "hook"]) : visit < 0 ? "visit" : "" // at most one surprise in ten minutes
      if (rare < 0) rare = 600 + 400 * random()
      if (extra) acts[extra].mood = kind
      go(extra || other())
    }
    if (kind === "idle") worked = 0
    if (visit < 0 && now === "visit") visit = (sick ? 50 : 110) + 80 * random()
    if (next) {
      if (!play) set = max(0, set - dt / (acts[now].props ? 1.2 : 0.7))
      if (!set && !seen) { now = next; next = ""; t = 0; until = 21 + 19 * random(); blend = 0; held = away = false; bar = 13; foot.x = at[0]; foot.u = 1; foot.go = 0; walk = acts[now].x !== undefined; if (!walk) foot.side = foot.x < 7 ? 1 : foot.x > 14 ? -1 : foot.side; page = 1; pace = 0; up = 0; leap = 0; chalk = 0; marks = []; leg = -1; found = 0; sunk = H; soil = Array(W * H).fill(1); flick = 1; slide = 0 }
    } else if (!walk) { t += acts[now].x === undefined ? dt : long; if (acts[now].x !== undefined || acts[now].props) set = min(1, set + dt / (now === "lens" ? 1.1 : 0.7)) }
    busy = !next && !walk && set === 1

    // Gags
    if (play && (g += mid * (1 + 0.5 * wide) * (next ? 1.6 : 1)) >= length(gag)) { play = false; blend = 0 }
    seen = near(seen, play ? 1 : 0, dt / 0.4)
    if (busy && !play && !seen && !habit && (rest -= long * rate) < 0) {
      const wild = high && !!acts[now].wild && random() < 0.6, all = Object.keys((wild ? acts[now].wild : acts[now].gags) ?? {})
      if (all.length) { gag = pick(now + wild, all); g = 0; play = true; rest = (2 + 4 * random()) * (acts[now].asleep ? 2 : 1); blend = 0; dream = floor(random() * DREAMS.length) }
    }

    // Where he should be, and his face
    face = { lid: 0, look: foot.side < 0 ? 2 : 1, down: 2, mouth: 0, eyes: 0, front: 0, smile: 0 }
    heat = near(heat, high ? 0.12 : 0, dt * 2)
    if (walk) {
      const goal = acts[now].x!
      if (gap < 1.5) foot.u += dt * (1 + 0.4 * wide) / 0.36
      if (foot.u >= 1) {
        foot.x += foot.go; foot.u = 0; foot.go = clamp(goal - foot.x, -3.4, 3.4)
        if (abs(foot.go) > 0.6) foot.side = -sign(foot.go)
        else { walk = false; blend = 0 }
      }
      const h = abs(foot.go) / 1.1
      if (foot.u < 0.5) lie(foot.x, 14, h * ease(foot.u * 2)); else lie(foot.x + foot.go * ease(foot.u * 2 - 1), 14, h * (1 - ease(foot.u * 2 - 1)))
    }
    if (!walk) acts[now].live(dt)
    alive(dt)
    if (wide > 0.5) {
      if ((twitch -= dt) < 0) twitch = 0.2 + 0.7 * random()
      if (twitch < 0.08) { to[0] += twitch < 0.04 ? 1 : -1; face.look = twitch < 0.04 ? 1 : 2 }
      if (often(2, dt)) bit(at[0] + 6 * random(), at[1] - 1, 10 * (random() - 0.5), -6, 0.5, random() < 0.5 ? AMBER : WHITE, 14)
    }
    to[0] = clamp(to[0], 0, W - 6); to[1] = clamp(to[1], during("stuck") ? -2 : 0, sunk < H ? 20 : H - 5)
    for (let i = 2; i < to.length; i += 2) { const over = max(-to[i], to[i] - W + 2, 0); if (over) { to[i] = clamp(to[i], 0, W - 2); to[i + 1] -= over } } // no room on the floor: up the wall

    if (sunk === H) { to[3] = min(to[3], to[1] + 4.5); to[5] = min(to[5], to[1] + 5.5) } // his neck stays on

    // He follows, never faster than SPEED: whatever changes above, he gets there smoothly.
    const was = ease(blend), old = at; blend = min(1, blend + dt / 0.5)
    const far = max(...to.map((v, i) => (i % 2 ? 0 : hypot(v - at[i], to[i + 1] - at[i + 1])))), k = far ? min(blend < 1 ? (ease(blend) - was) / (1 - was) : 1, SPEED * dt * (sunk === 12 ? 0.5 : at[1] > H - 4 && to[1] < at[1] ? 0.4 : 1) / far) : 1 // slower out of the book and up through the floor: he comes bit by bit
    at = at.map((v, i) => v + (to[i] - v) * k); gap = far * (1 - k)
    // Only his tail comes late, and swings out.
    for (const a of [0, 1]) {
      swing[a] = clamp(swing[a] - (at[18 + a] - old[18 + a]) * (acts[now].hand ? 0.2 : 0.7), -1.6, 1.6)
      for (let i = 0; i < 2; i++) { sway[a] -= (190 * swing[a] + 9 * sway[a]) * dt / 2; swing[a] += sway[a] * dt / 2 }
    }
    bend()
    fright = near(fright, next && (acts[next].mood ?? "idle") !== "idle" && since < 0.5 ? 1 : 0, dt * 6)
    rod = near(rod, max(2, (held ? shape[19] - 1 : bar) - fly()), dt * 24)
    lid = near(lid, face.lid, dt * 9); look = near(look, face.look, dt * 9); down = near(down, face.down, dt * 9); mouth = near(mouth, face.mouth, dt * 9); eyes = near(eyes, face.eyes, dt * 6); front = near(front, face.front, dt * 7); smile = near(smile, face.smile, dt * 7)
    wide = near(wide, high ? 1 : 0, dt / 0.6)
    for (const b of bits) { b.t += b.ch === "z" && !busy ? 4 * dt : long; b.x += b.vx * dt; b.y += b.vy * dt; b.vy += b.fall * dt }
    bits = bits.filter((b) => b.t < b.life && b.y < H)
  }
  const bend = () => { shape = at.map((v, i) => i < 12 ? v : clamp(v + clamp(swing[i % 2], -1.6, 1.6) * ((i >> 1) - 5) / 4, 0, i % 2 ? max(v, H - 2) : W - 2)) }
  lie(10); at = to; bend()

  return {
    step(ms: number, mood: Mood, wired: boolean, swollen = false): Picture {
      tap = false; sick = swollen
      if (ms > 0) tick(ms, mood, wired)
      px = Array(W * H).fill(0); text = []
      acts[now].draw(set)
      behind = true
      for (const b of [...bits.filter((b) => b.ch), ...bits.filter((b) => !b.ch)]) { // letters first, as a spark would hide them
        const k = min(1, b.t / (b.ch ? 0.4 : 0.15)) * clamp((b.life - b.t) / (0.4 * b.life)), film = FILMS[b.ch]
        if (film) { const rows = film[min(film.length - 1, floor(b.t * 5))]; art(b.x - rows[0].length / 2, b.y - rows.length / 2, rows, k) }
        else if (b.ch) say(b.y < 6 ? "Z" : b.ch, clamp(b.x + 0.6 * sin(b.t * 3), 0, W - 1), b.y, k)
        else dot(b.x, b.y, b.ink, k)
      }
      behind = false
      return { px, text, wait: now === "sleep" && busy && (gag === "dream" ? seen === (play ? 1 : 0) : !play && !seen) && !high && blend === 1 && abs(swing[1]) + abs(sway[1]) < 0.3 ? 220 : kind === "idle" && busy && !play && !seen && !high && blend === 1 && flick > 0 && !slide ? 130 : 70, tap }
    },
  }
}
