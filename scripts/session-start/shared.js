/** The part of a chat that every project shares: the system messages, without Lokal's own instructions, which OpenCode adds to them after a summary. */
export const shared = (messages) => messages.filter((m) => m.role === "system")
  .map((m) => ({ ...m, content: m.content.replace(/\n\n<context key="lokal\.[^"]*">.*?<\/context>/gs, "") }))
