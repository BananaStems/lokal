# Agent skills

Lokal's own skills, separate from Claude's (~/.claude and ~/.agents are unreadable to it).
All four modes load this folder through links: scripts/{kit,kit-tor,project,project-tor}/skills -> ../../skills.
The agent cannot write here; add skills with Claude Code.

One folder per skill: `skills/<name>/SKILL.md`, name in lowercase-hyphen form, matching the folder:

    ---
    name: <name>
    description: <what it does and when to use it>
    ---
    <instructions>

Check it loads: scripts/agent.sh run "List the names of every skill available to you via your skill tool."
