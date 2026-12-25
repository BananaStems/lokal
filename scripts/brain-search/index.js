// OpenCode plugin: the tool brain_search (search.js) for this project's notes and the chats of this session's list.
import { Database } from "bun:sqlite"
import { search } from "./search.js"

const open = (path, readOnly) => new Database(path, readOnly ? { readonly: true } : { create: true, readwrite: true })

export default {
  id: "lokal.brain-search",
  setup: (ctx) => ctx.tool.transform((ed) => ed.add({
    name: "brain_search",
    options: { codemode: false }, // without it the model is not offered the tool
    description: "Search this project's notes and everything said in its chats, also before a summary. Give key words, and other words for the same thing.",
    input: { type: "object", properties: { query: { type: "string" } }, required: ["query"], additionalProperties: false },
    execute: async ({ query }, { sessionID }) => {
      const data = process.env.XDG_DATA_HOME // agent.sh sets it by the list a chat began in, so the lists stay apart
      return { content: search({ open, brain: process.cwd() + "/brain", store: data + "/opencode/opencode.db", index: data + "/brain-search.db", query, sessionID }) }
    },
  })),
}
