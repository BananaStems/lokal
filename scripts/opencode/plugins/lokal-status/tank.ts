// The brain in its tank. No imports, so it can be tested and drawn outside OpenCode.
export const BW = 15, BH = 14 // pixels; two rows make one line on the screen

// The launcher's greens, and what they turn into as the brain fills up: d fold, g stem, o shade, m brain, h light.
const INK: Record<string, [number, number]> = { d: [0x005f00, 0x5f3f00], g: [0x008700, 0x875f00], o: [0x00af5f, 0xaf7700], m: [0x00d75f, 0xffaf00], h: [0x87ff87, 0xffdf87] }
const AIR = 0x03120c, LIGHT = 0xd7ffe7
/** None, six sizes on the way to the limit, and the swollen one breathing in and out. The number: how amber it is. */
const ART: [string, number][] = [["", 0],
  [".h.m./hmdmm/mmdmo/.ogo.", 0],
  [".hm.hm./hmmdmdm/mdmdmmm/mmmdmdo/.oogoo.", 0],
  [".hm.hm./hmmdmdm/mdmdmmm/mmddmdm/mdmdmmo/.oogoo.", 0],
  [".hmm.hmm./hmdmdmmdm/mdmmdmdmm/mmmddmmdm/mddmdmdmo/..oogoo..", 0],
  [".hmm.hmm./hmdmdmmdm/mdmmdmdmm/mmmddmmmm/mddmdmddm/ommmdmmmo/..oogoo..", 0.35],
  ["..hmm.hmm../.hmdmdmmdm./hmdmmdmdmmm/mmmmddmmmdm/mddmmdmmdmm/mmmddddmmdo/.ooomdmooo./....ogo....", 0.7],
  ["...hmm.hmm.../.hhmdmdmmdmm./hmmdmmdmmdmmm/hmdmmmdmdmmdm/mmmmdddmmmmmm/mdmmmmdmmdmdm/mmddmmdmmmddo/.ooommdmmooo./....oogoo....", 1],
  ["..hhmm.hmmm../.hhmdmdmmdmm./hmmdmmdmmdmmm/hmdmmmdmdmmdm/mmmmdddmmmmmm/mdmmmmdmmdmdm/mmddmmdmmmddm/ommmmmdmmmmmo/.oooomdmoooo./....oogoo....", 1]]
/** How far each of them drifts to either side, and up and down. */
const DRIFT = [[0, 0], [2, 2], [2, 1], [1, 1], [1, 1], [1, 1], [0, 1], [0, 0], [0, 0]]
const AW = 13, AH = 10 // each of them in the middle of a field of this size
// The first row stays empty, so that the tank stands free. l m d steel from light to dark, g glass, r where the light falls on it, w what is inside, 1 to 4 the lights on the base.
const TANK = [..."..............." + "..lmmmmmmmmmd.." + ".gwwwwwwwwwwwg." + "gwwwwwwwwwwwwwg" + "rwwwwwwwwwwwwwg" + "rwwwwwwwwwwwwwg" + "rwwwwwwwwwwwwwg" +
  "gwwwwwwwwwwwwwg" + "rwwwwwwwwwwwwwg" + "gwwwwwwwwwwwwwg" + "gwwwwwwwwwwwwwg" + ".gwwwwwwwwwwwg." + ".lm1m2mmm3m4md." + "lmmmmmmmmmmmmmd"]
const PART: Record<string, number> = { ".": 0, l: 0x7fbf9f, m: 0x3f6f57, d: 0x1f3f2f, g: 0x1f6f4f, r: 0x9fdfc7 }

const { sin, cos, floor, abs, min, max, PI } = Math
const clamp = (n: number) => max(0, min(1, n)), ease = (n: number) => clamp(n) ** 2 * (3 - 2 * clamp(n))
const near = (a: number, b: number, by: number) => a + max(-by, min(by, b - a))
/** Rests on whole numbers and glides from one to the next, so the brain is sharp most of the time. */
const steps = (n: number) => floor(n) + ease((n - floor(n)) * 2 - 0.5)
function mix(a: number, b: number, k: number) {
  const one = (s: number) => Math.round(((a >> s) & 255) * (1 - k) + ((b >> s) & 255) * k) << s
  return k <= 0 ? a : k >= 1 ? b : one(16) | one(8) | one(0)
}
const BRAINS = ART.map(([art, amber]) => {
  const px: number[] = Array(AW * AH).fill(0), rows = art.split("/"), w = rows[0].length, h = art ? rows.length : 0
  rows.forEach((row, y) => [...row].forEach((c, x) => { if (INK[c]) px[(y + ((AH - h) >> 1)) * AW + ((AW - w) >> 1) + x] = mix(...INK[c], amber) }))
  return { px, w, h }
})

export function createTank(random = Math.random) {
  let time = 0, bath = 0, knock = 9, grew = 9 // seconds: its clock, and since a clean-up, a knock and new notes began
  let size = 0, was = 0, foam = 0, level = 1, dx = 0, dy = 0, swing = 0, pull = 0 // sizes as in ART, shares from 0 to 1, pixels
  let bubbles: { x: number; y: number; v: number }[] = [], sparks: { x: number; y: number; dx: number; dy: number; t: number }[] = []
  const rings: number[] = Array(BW).fill(0) // where a bubble has just burst

  /** share: the brain's size out of the limit, 0 without one. washing: a clean-up is under way. active: sparks a second. tap: the worm knocks
   *  on the glass. Gives BW * BH colours 0xRRGGBB, row by row, and the ms until the next picture is worth drawing. */
  return (ms: number, share: number, washing: boolean, active: number, tap: boolean) => {
    const dt = min(ms, 150) / 1000 // a long pause between two pictures must not show as a jump
    time += dt
    const goal = share && min(7, 1 + floor(share * 6))
    size = near(size, goal, dt * 2.5)
    grew = share > was && was && grew > 1.5 ? 0 : grew + dt // the AI has just written something down
    was = share
    bath = washing ? bath + dt : 0
    foam = near(foam, bath > 4 ? 1 : 0, dt * 0.7)
    level = near(level, bath && bath < 2 ? 0.12 : 1, dt * 0.6) // a clean-up begins with fresh liquid
    knock = tap ? 0 : knock + dt
    const over = clamp(size - 6), amber = clamp((size - 4) / 3), throb = 0.5 - 0.5 * cos(time * 2.6)
    const at = size + over * throb, low = min(ART.length - 1, floor(at)), next = min(ART.length - 1, low + 1)
    pull += (tap ? 11 * (1 - 0.8 * over) : 0) - (45 * swing + 5 * pull) * dt; swing += pull * dt // it swings on its wires, a swollen one is wedged in
    const wide = BRAINS[low].w || 5, high = BRAINS[low].h || 4, [aside, down] = DRIFT[min(8, Math.round(at))]
    dx = near(dx, aside * sin(time * 0.31) + 1.2 * foam * sin(time * 5), dt * 6); dy = near(dy, down * sin(time * 0.7 + 1) + (1 - level) * ((AH - high) >> 1), dt * 2)
    const left = 1 + steps(dx) + swing, top = 2 + steps(dy), glow = grew < 1.5 ? 0.4 * sin(PI * grew / 1.5) : 0
    const surface = 2.4 + (1 - level) * 9

    const px: number[] = TANK.map((c) => PART[c] ?? 0)
    const inside = (x: number, y: number) => TANK[y * BW + x] === "w"
    /** A soft dot; x and y may lie between two pixels. */
    const dot = (x: number, y: number, color: number, k: number) => {
      for (let i = 0; i < 4; i++) {
        const cx = floor(x) + (i & 1), cy = floor(y) + (i >> 1)
        if (cx >= 0 && cx < BW && cy > 1 && cy < BH && inside(cx, cy)) px[cy * BW + cx] = mix(px[cy * BW + cx], color, k * (1 - abs(x - cx)) * (1 - abs(y - cy)))
      }
    }

    // The liquid with some light in it, and its surface.
    for (let y = 2; y < 12; y++) for (let x = 1; x < 14; x++) if (inside(x, y)) {
      const deep = (y - 2) / 9, clean = mix(mix(0x00573a, 0x00603f, foam), 0x002a1a, deep), murky = mix(0x5a4000, 0x2b1c00, deep)
      const lit = mix(mix(clean, murky, amber * (1 - foam)), LIGHT, 0.05 + 0.05 * sin(x * 0.55 + y * 0.4 - time * 0.8))
      const wave = surface + 0.35 * sin(x * 0.9 + time * 1.6) * (1 + over + foam), under = clamp(y - wave + 0.5)
      px[y * BW + x] = mix(mix(AIR, lit, under), mix(0x00af7f, 0xcf9f3f, amber), 0.55 * clamp(1 - abs(y - wave)) + 0.4 * rings[x] * clamp(1.4 - abs(y - wave)))
    }

    // Two wires hold it. While the AI works, light runs down them.
    if (size) for (const s of [-1, 1]) {
      const from = 7 + s * 2, to = left + 6 + s * Math.round(wide * 0.22), end = top + ((AH - high) >> 1) + 1
      for (let y = 2; y < end; y++) {
        const k = (y - 2) / max(1, end - 3), beat = ((time * 1.3 + (s + 1) / 4) % 1) * 1.8 - 0.4
        dot(steps(from + (to - from) * k), y, mix(0x4fbf8f, 0xffffff, min(1, active / 3) * clamp(1 - 2.5 * abs(k - beat))), 0.75 * clamp(size))
      }
    }

    // The brain, between two of its sizes.
    const pick = (b: number[], x: number, y: number, behind: number) => {
      const c = floor(x), r = floor(y), one = (c: number, r: number) => (c >= 0 && c < AW && r >= 0 && r < AH && b[r * AW + c]) || behind
      return mix(mix(one(c, r), one(c + 1, r), x - c), mix(one(c, r + 1), one(c + 1, r + 1), x - c), y - r)
    }
    for (let y = 2; y < 12; y++) for (let x = 1; x < 14; x++) if (inside(x, y)) {
      const i = y * BW + x, behind = px[i], a = pick(BRAINS[low].px, x - left, y - top, behind), b = pick(BRAINS[next].px, x - left, y - top, behind), c = mix(a, b, at - low)
      if (c !== behind) px[i] = mix(c, LIGHT, glow)
    }

    // Sparks run along its folds.
    if (size && random() < active * dt) sparks.push({ x: (random() - 0.5) * wide * 0.7, y: (random() - 0.5) * high * 0.6, dx: (random() - 0.5) * 9, dy: (random() - 0.5) * 5, t: 0 })
    sparks = sparks.filter((s) => (s.t += dt) < 0.5)
    for (const s of sparks) dot(left + AW / 2 - 0.5 + s.x + s.dx * s.t, top + AH / 2 - 0.5 + s.y + s.dy * s.t, 0xf7fff7, sin(2 * PI * s.t))

    // Bubbles: one now and then, many when it boils, when it is washed and after a knock.
    const rate = 0.4 + 5 * over + 9 * foam + (knock < 0.5 ? 14 : 0)
    if (level > 0.9 && random() < rate * dt) bubbles.push({ x: knock < 0.5 ? 1.5 + 2 * random() : 2 + 10 * random(), y: knock < 0.5 ? 7 + 2 * random() : 11, v: 2.2 + 2 * random() + 2 * max(over, foam) })
    bubbles = bubbles.filter((b) => { b.y -= b.v * dt; b.x += 0.8 * sin(time * 4 + b.v * 9) * dt; if (b.y > surface) return true; rings[max(0, min(BW - 1, Math.round(b.x)))] = 1; return false })
    for (const b of bubbles) dot(b.x, b.y, mix(mix(0x9fffcf, 0xffe7a7, amber), 0xe7ffff, foam), 0.75)
    rings.forEach((r, x) => { rings[x] = max(0, r - dt * 2.5) })

    // Suds on top while it is washed.
    if (foam) for (let i = 0; i < 7; i++) {
      const cx = 1.2 + i * 1.95 + 0.5 * sin(time * 0.7 + i * 2), cy = 2.1 + 1.3 * sin(i * 2.6) + 0.5 * sin(time * 0.9 + i), r = foam * (1.6 + 0.6 * sin(i * 2.3 + time * 0.6))
      for (let y = 2; y < 7; y++) for (let x = 1; x < 14; x++) if (inside(x, y))
        px[y * BW + x] = mix(px[y * BW + x], x - cx + y - cy > 1 ? 0x9fd7c7 : 0xe7fff7, clamp(r - Math.hypot(x - cx, y - cy) + 0.5))
    }

    // The light on the glass, the glass where the worm knocks, the lights on the base and steam from under the lid.
    for (const [x, y, k] of [[3, 3, 0.3], [2, 4, 0.35], [2, 5, 0.25], [12, 9, 0.12]]) px[y * BW + x] = mix(px[y * BW + x], LIGHT, k)
    for (const y of [6, 7, 8]) px[y * BW] = mix(px[y * BW], 0xffffff, clamp(1 - 4 * knock))
    TANK.forEach((c, i) => {
      if (!(+c > 0)) return
      const on = c === "1" ? 1 : active < 1 ? 0 : clamp(1.6 * sin(time * (3 + +c) + +c * 2)), alarm = over * (0.35 + 0.65 * throb)
      px[i] = mix(mix(0x1f3f2f, 0x87ff87, on), 0xffaf00, alarm)
    })
    if (over) for (let x = 1; x < 7; x++) px[x] = mix(0, 0x9fafa7, over * 0.7 * clamp(sin(time * 3 + x * 2.1) - 0.3))
    const moves = foam || level < 1 || knock < 2 || size !== goal || glow
    return { px, wait: moves ? 100 : over || active > 1 ? 140 : 180 }
  }
}
