# Agent skills

The AI's skills in Lokal: short guides that it loads when a task calls for them. It cannot see skills made for other agents (`~/.claude`, `~/.agents`).
All four modes load this folder through links: scripts/{kit,kit-tor,project,project-tor}/skills -> ../../skills.
The AI cannot write here, so add a skill yourself, from outside Lokal. A file you added stays when Lokal updates.

The security skills (`offensive-*`) load only in projects with `pentest` in the name, such as `client-pentest`:
listing them more than doubles the start of a session. opencode.jsonc hides them, scripts/agent.sh shows them.

One folder per skill: `skills/<name>/SKILL.md`, name in lowercase-hyphen form, matching the folder:

    ---
    name: <name>
    description: <what it does and when to use it>
    ---
    <instructions>

Check it loads: scripts/agent.sh run "List the names of every skill available to you via your skill tool."
