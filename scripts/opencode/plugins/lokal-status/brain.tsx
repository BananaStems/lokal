// The brain in its tank: how much the project's brain holds.
import { lstat, readdir } from "node:fs/promises"
import { createSignal } from "solid-js"

const FULL = 1_000_000 // characters; from here on the tank's brain does not grow

/** The size of the .md files at and under a path. Links are not followed. */
async function measure(path: string): Promise<number> {
  const at = await lstat(path).catch(() => undefined)
  if (at?.isDirectory()) return (await Promise.all((await readdir(path).catch(() => [])).map((f) => measure(`${path}/${f}`)))).reduce((a, b) => a + b, 0)
  return at?.isFile() && path.endsWith(".md") ? at.size : 0
}

export function createBrain() {
  const [size, setSize] = createSignal(0)
  return {
    /** Its size out of FULL, 0 without a brain: what the tank shows. */
    share: () => size() / FULL,
    /** 3.1K chars, 44K chars, 1.2M chars. At most 13 characters. */
    label() {
      const n = size(), [k, unit] = n < 999_500 ? [n / 1000, "K"] : [n / 1_000_000, "M"]
      return `${+k.toFixed(k < 10 ? 1 : 0)}${unit} chars`
    },
    /** Measures brain/INDEX.md and brain/notes/; called every 3 s. */
    async poll() {
      const [index, notes] = await Promise.all(["brain/INDEX.md", "brain/notes"].map(measure))
      setSize(index + notes)
    },
  }
}
