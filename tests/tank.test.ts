// The brain's tank, checked without OpenCode: node tests/tank.test.ts
import { BH, BW, createTank } from "../scripts/opencode/plugins/lokal-status/tank.ts"

let bad = 0
const check = (ok: unknown, what: string) => { console.log(ok ? "ok  " : "FAIL", what); if (!ok) bad++ }
/** The same numbers on every run. */
const dice = (seed: number) => () => ((seed = (seed * 48271) % 2147483647) - 1) / 2147483646
const parts = (c: number) => [c >> 16, (c >> 8) & 255, c & 255]
const green = (c: number) => { const [r, g, b] = parts(c); return g > 150 && b < 150 && r < 160 }, amber = (c: number) => { const [r, g, b] = parts(c); return r > 200 && g > 120 && b < 90 }
const run = (share: number, s = 10, washing = false) => { const t = createTank(dice(7)); let p; for (let i = 0; i < s * 10; i++) p = t(100, share, washing, false); return p!.px }
const count = (px: number[], is: (c: number) => boolean) => px.filter(is).length

const sizes = [0, 0.05, 0.25, 0.4, 0.6, 0.9].map((share) => run(share).filter((c) => { const [r, g] = parts(c); return g > 150 && r < 215 }).length)
check(sizes.every((n, i) => !i || n > sizes[i - 1] + (i < 2 ? 10 : 0)), `no brain without notes, and it covers more with every step ${sizes.map((n) => n - sizes[0])}`)
check(count(run(0.6), amber) === 0 && count(run(1), amber) > 50, `green below the limit, amber from the limit on ${count(run(0.6), amber)} ${count(run(1), amber)}`)
check(count(run(1.1, 10, true), (c) => parts(c).every((n) => n > 200)) > 8 && count(run(1.1), (c) => parts(c).every((n) => n > 200)) === 0, "suds while it is washed, and only then")

// Two hours with everything that can happen, at random.
const r = dice(3), t = createTank(dice(5)); let share = 0.3, washing = false, was: number[] | undefined, most = 0, mean = 0, odd = 0, slow = 0
const from = performance.now(), N = 72_000
for (let i = 0; i < N; i++) {
  if (r() < 0.003) share = r() * 1.4
  if (r() < 0.002) washing = !washing
  const { px, wait } = t(100, share, washing, r() < 0.002)
  if (px.length !== BW * BH || px.some((c) => !Number.isInteger(c) || c < 0 || c > 0xffffff) || !(wait >= 50 && wait <= 500)) odd++
  if (was) {
    const by = px.map((c, j) => Math.max(...parts(c).map((n, k) => Math.abs(n - parts(was![j])[k]))))
    const now = by.reduce((a, b) => a + b) / by.length
    most = Math.max(most, by.filter((n) => n > 100).length); mean = Math.max(mean, now)
  }
  was = px
}
slow = (performance.now() - from) / N
check(!odd, "two hours of pictures, each with every pixel a colour")
check(most <= 50 && mean < 45, `nothing jumps: from one picture to the next at most ${most} of ${BW * BH} pixels change much, ${mean.toFixed(0)} of 255 on average`)
check(slow < 0.5, `quick: ${slow.toFixed(3)} ms a picture, with this check`)

for (const [share, washing] of [[0.6, false], [1.1, false], [1.1, true]] as const) {
  const t = createTank(dice(4)); let old = "", time = 0, moved = -9, moving = 0; const bobs: number[] = []
  for (let i = 0; i < 40; i++) old = t(100, share, washing, false).px.join()
  while (time < 3600) { const p = t(100, share, washing, false), now = p.px.join(); time += 0.1; if (now !== old) { if (time - moved > 5) bobs.push(time); moved = time; moving++ } old = now }
  const gaps = bobs.slice(1).map((b, i) => b - bobs[i])
  check(gaps.length > 50 && gaps.every((g) => g > 29 && g < 61) && moving < 0.06 * 36_000, `a still picture at ${share}${washing ? ", washed" : ""}, but for a short bob every 30 to 60 s (it moves ${(moving / 360).toFixed(1)} % of the time)`)
}
const calm = createTank(dice(9)); for (let i = 0; i < 100; i++) calm(100, 0.4, false, false)
const before = calm(100, 0.4, false, false).px, after = calm(3_600_000, 0.4, false, false).px
check(before.filter((c, i) => Math.max(...parts(c).map((n, k) => Math.abs(n - parts(after[i])[k]))) > 100).length < 25, "an hour asleep is no jump")
const still = createTank(dice(9)), hit = createTank(dice(9)); let apart = 0
for (let i = 0; i < 120; i++) { const a = still(100, 0.4, false, false).px, b = hit(100, 0.4, false, i === 100).px; if (i > 100) apart = Math.max(apart, a.filter((c, j) => c !== b[j]).length) }
check(apart > 25, `a knock on the glass moves it (${apart} pixels)`)
console.log(bad ? `${bad} failed` : "all passed"); process.exit(bad ? 1 : 0)
