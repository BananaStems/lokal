// The brain in its tank. No imports, so it can be tested and drawn outside OpenCode.
export const BW = 15, BH = 14 // pixels; two rows make one line on the screen

// The launcher's greens, and what they turn into as the brain fills up: d fold, g stem, o shade, m brain, h light.
const INK: Record<string, [number, number]> = { d: [0x005f00, 0x5f3f00], g: [0x008700, 0x875f00], o: [0x00af5f, 0xaf7700], m: [0x00d75f, 0xffaf00], h: [0x87ff87, 0xffdf87] }
/** None, and seven sizes on the way to the limit. The number: how amber it is. */
const ART: [string, number][] = [["", 0],
  [".h.m./hmdmm/mmdmo/.ogo.", 0],
  [".hm.hm./hmmdmdm/mdmdmmm/mmmdmdo/.oogoo.", 0],
  [".hm.hm./hmmdmdm/mdmdmmm/mmddmdm/mdmdmmo/.oogoo.", 0],
  [".hmm.hmm./hmdmdmmdm/mdmmdmdmm/mmmddmmdm/mddmdmdmo/..oogoo..", 0],
  [".hmm.hmm./hmdmdmmdm/mdmmdmdmm/mmmddmmmm/mddmdmddm/ommmdmmmo/..oogoo..", 0.35],
  ["..hmm.hmm../.hmdmdmmdm./hmdmmdmdmmm/mmmmddmmmdm/mddmmdmmdmm/mmmddddmmdo/.ooomdmooo./....ogo....", 0.7],
  ["...hmm.hmm.../.hhmdmdmmdmm./hmmdmmdmmdmmm/hmdmmmdmdmmdm/mmmmdddmmmmmm/mdmmmmdmmdmdm/mmddmmdmmmddo/.ooommdmmooo./....oogoo....", 1]]
const AW = 13, AH = 10 // each of them in the middle of a field of this size
// The first row stays empty, so that the tank stands free. l m d steel from light to dark, g glass, r where the light falls on it, w what is inside.
const TANK = [..."..............." + "..lmmmmmmmmmd.." + ".gwwwwwwwwwwwg." + "gwwwwwwwwwwwwwg" + "rwwwwwwwwwwwwwg" + "rwwwwwwwwwwwwwg" + "rwwwwwwwwwwwwwg" +
  "gwwwwwwwwwwwwwg" + "gwwwwwwwwwwwwwg" + "gwwwwwwwwwwwwwg" + "gwwwwwwwwwwwwwg" + ".gwwwwwwwwwwwg." + ".lmmmmmmmmmmmd." + "lmmmmmmmmmmmmmd"]
const PART: Record<string, number> = { ".": 0, l: 0x7fbf9f, m: 0x3f6f57, d: 0x1f3f2f, g: 0x1f6f4f, r: 0x9fdfc7 }

const { sin, floor, min, max } = Math
const clamp = (n: number) => max(0, min(1, n)), near = (a: number, b: number, by: number) => a + max(-by, min(by, b - a))
function mix(a: number, b: number, k: number) {
  const one = (s: number) => Math.round(((a >> s) & 255) * (1 - k) + ((b >> s) & 255) * k) << s
  return k <= 0 ? a : k >= 1 ? b : one(16) | one(8) | one(0)
}
const BRAINS = ART.map(([art, amber]) => {
  const px: number[] = Array(AW * AH).fill(0), rows = art.split("/")
  rows.forEach((row, y) => [...row].forEach((c, x) => { if (INK[c]) px[(y + ((AH - rows.length) >> 1)) * AW + ((AW - row.length) >> 1) + x] = mix(...INK[c], amber) }))
  return px
})

export function createTank(random = Math.random) {
  let size = 0, foam = 0, rest = 20, bob = 9 // as in ART; a share from 0 to 1; seconds until it bobs, and since it last did

  /** A still picture nearly always, so that it does not distract: the brain bobs once now and then, and when the worm knocks on the
   *  glass (tap). share: the brain's size out of the limit, 0 without one. washing: a clean-up is under way, so there are suds on top.
   *  Gives BW * BH colours 0xRRGGBB, row by row, and the ms until the next picture is worth drawing. */
  return (ms: number, share: number, washing: boolean, tap: boolean) => {
    const dt = min(ms, 150) / 1000 // a long pause between two pictures must not show as a jump
    const goal = share && min(7, 1 + floor(share * 6))
    size = near(size, goal, dt * 2.5); foam = near(foam, washing ? 1 : 0, dt); bob += dt; rest -= ms / 1000
    if (bob > 2.4 && (tap || rest < 0)) { bob = 0; rest = 30 + 30 * random() }
    const up = bob < 2.4 ? max(-1, min(1, 1.7 * sin(bob * 2.618))) : 0, low = floor(size), amber = clamp((size - 4) / 3) * (1 - foam)

    const px = TANK.map((c) => PART[c] ?? 0)
    TANK.forEach((c, i) => {
      if (c !== "w") return
      const x = i % BW, y = floor(i / BW), deep = (y - 2) / 9, r = floor(y - 2 + up)
      const liquid = mix(mix(y > 2 ? 0x00573a : 0x007f57, 0x002a1a, deep), mix(y > 2 ? 0x5a4000 : 0x8f6f1f, 0x2b1c00, deep), amber)
      const one = (b: number[], r: number) => (r >= 0 && r < AH && b[r * AW + x - 1]) || liquid
      const brain = (b: number[]) => mix(one(b, r), one(b, r + 1), y - 2 + up - r)
      px[i] = mix(brain(BRAINS[low]), brain(BRAINS[min(7, low + 1)]), size - low)
      for (let n = 0; foam && n < 7; n++) { // suds: seven round heaps
        const dx = x - 1.2 - n * 1.95, dy = y - 2.1 - 1.3 * sin(n * 2.6)
        px[i] = mix(px[i], dx + dy > 1 ? 0x9fd7c7 : 0xe7fff7, clamp(foam * (1.6 + 0.6 * sin(n * 2.3)) - Math.hypot(dx, dy) + 0.5))
      }
    })
    return { px, wait: bob < 2.4 || size !== goal || foam !== (washing ? 1 : 0) ? 100 : 500 }
  }
}
