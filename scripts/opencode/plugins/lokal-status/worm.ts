// The sidebar worm. frame(mode, t) gives 6 rows of 35 pixels, in the letters of scripts/dash/art.py. A space is see-through; z is a letter z.
export const W = 35, H = 6
const HEAD = [" mmmm ", "mllmmm", "mmkmkm", "mmmmmm", " mmmm "], SHUT = "mmdmdm"
export function frame(mode: "idle" | "thinking" | "doing", t: number) {
  const px = Array.from({ length: H }, () => Array(W).fill(" "))
  const dot = (x: number, y: number, c: string) => { if (px[y]?.[x] !== undefined) px[y][x] = c }
  // Doing: bunch up into an arch, then stretch forward, a step at a time across the panel.
  const step = t % 6, arch = mode === "doing" ? [0, 1, 2, 2, 1, 0][step] : 0
  const len = (mode === "thinking" ? 6 : 7) - arch
  const tail = mode === "doing" ? ((Math.floor(t / 6) * 2 + (step < 3 ? arch : 2)) % (W + 14)) - 14 : 10
  const sway = mode === "thinking" ? [0, 0, 1, 1, 0, 0, -1, -1][Math.floor(t / 2) % 8] : 0
  for (let i = 0; i <= len; i++) {
    const y = H - 2 - Math.round(arch * Math.sin((Math.PI * i) / len))
    if (i) dot(tail + i, y, i % 3 === 2 ? "m" : "l")
    dot(tail + i, y + 1, "m")
  }
  const hx = tail + len - 1 + sway, hy = mode === "thinking" ? 0 : 1, shut = mode === "idle" || t % 24 === 0 // asleep, or a blink
  HEAD.forEach((r, j) => [...(j === 2 && shut ? SHUT : r)].forEach((c, i) => c !== " " && dot(hx + i, hy + j, c)))
  if (mode === "thinking") for (let i = 0; i < Math.floor(t / 3) % 4; i++) dot(tail + 14 + i * 2, 1, "l")
  if (mode === "idle") { if (t % 4 > 0) dot(hx + 7, 2, "z"); if (t % 4 > 1) dot(hx + 9, 0, "z") }
  return px.map((r) => r.join(""))
}
