// The project's goal: the text under "## Goal" in brain/INDEX.md.

/** Where the section begins and ends; the end of the file twice without one. */
function place(lines: string[]) {
  const next = (from: number, is: RegExp) => { const i = lines.findIndex((l, n) => n >= from && is.test(l)); return i < 0 ? lines.length : i }
  const at = next(0, /^## Goal\s*$/)
  return [at, next(at + 1, /^## /)]
}

export function goalOf(md: string): string {
  const lines = md.split("\n"), [at, end] = place(lines)
  return lines.slice(at + 1, end).map((l) => l.replaceAll("\t", " ").replace(/^\s*- |\p{Cc}/gu, "").trim()).filter(Boolean).join("\n")
}

/** The file with this goal in place of its own; every other line stays. Without the section it is added before the first one. */
export function withGoal(md: string, goal: string): string {
  const lines = md.split("\n"), put = ["## Goal", ...goal.split("\n").map((l) => `- ${l}`)], [at, end] = place(lines), first = lines.findIndex((l) => l.startsWith("## "))
  if (at === lines.length) lines.splice(first < 0 ? at : first, 0, ...put, "")
  else lines.splice(at, end - at, ...put, ...lines.slice(at + 1, end).filter((l) => !l.trim()))
  return lines.join("\n")
}

/** A goal that somebody typed, as it will be read from the notes. */
export const plain = (typed: string) => goalOf(withGoal("", typed))

/** What the AI is told. OpenCode puts it between <context> tags, and shared.js cuts it out by them: a goal must not hold such a tag itself. */
export const instruction = (goal: string) => `The primary goal of this project, word for word:
${goal.replace(/<(?=\s*\/?\s*context\b)/gi, "‹")}
Keep every step in line with it.`
