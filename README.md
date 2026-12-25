<p align="center">
  <img src="docs/launcher.png" width="760" alt="Lokal's window in Terminal: the list of projects, the commands, the Tor and Performance switches and the state of the AI model">
</p>

# Lokal

Lokal is an AI coding agent that runs on your own Mac. Say what you want in plain words, and it writes the code, runs it and looks things up on the web. The AI model, your files and your chats stay on your Mac.

- **Your Mac does the work.** No account, no API key, no bill. The 35B model writes 35 to 50 tokens a second on an M3 Pro with 36 GB of memory.
- **One project at a time.** macOS's own sandbox shows the AI the project you opened and hides your other projects and the rest of your home folder. You can choose to [open a project without it](#opening-without-the-sandbox).
- **Its own browser.** The AI reads web pages in a browser that has none of your logins, behind a filter that refuses about 92,000 tracker and advertising addresses.
- **It remembers.** Each project has a brain: notes that the AI keeps and reads again next time. It can search its earlier chats too.
- **It can work alone.** Methhead mode goes on until the project's goal is met.

[Install](#install) · [Your first project](#your-first-project) · [In a chat](#in-a-chat) · [Methhead mode](#methhead-mode) · [What the AI can reach](#what-the-ai-can-reach) · [Tor](#tor) · [When something goes wrong](#when-something-goes-wrong) · [Uninstall](#uninstall) · [Version history](CHANGELOG.md)

## Install

You need a Mac with Apple Silicon (M1 or later), 32 GB of memory, 40 GB of free disk space and macOS 13 or later.

**With [Homebrew](https://brew.sh):**

```
brew install bananastems/tap/lokal
lokal
```

The first line installs the tools and the `lokal` command. The second sets Lokal up.

**Without Homebrew**, one line in Terminal does everything, Homebrew included. It asks for your Mac password once:

```
curl -fsSL https://raw.githubusercontent.com/BananaStems/lokal/stable/install.sh | bash
```

Both ways run the same installer. It asks whether you want extra skills for security testing (No is fine) and whether it may install or update the tools. Then it downloads the AI model: about 31 GB, roughly 45 minutes at 100 Mbit/s. If the download stops, run the same line again and it goes on from there. At the end it tests the model and the sandbox.

Open Lokal with its icon on your Desktop, or type `lokal` if you installed it with Homebrew. Everything lives in the folder `Lokal` in your home folder. For another folder, type `INSTALL_DIR=~/Apps/Lokal lokal` every time. The Desktop icon knows the folder by itself.

Already have Lokal? `brew install bananastems/tap/lokal` adds the `lokal` command to the copy you have.

## Your first project

1. Open Lokal and press **N**.
2. Type a name, such as `client-site`.
3. Drag in a folder with files the AI should work with, or press Enter for none. Lokal copies them, so your own folder stays as it is.
4. Press **Enter** to start the project, and say what you want.

The AI can read everything in the project. It writes into the project's `output` folder and leaves the files you gave it unchanged. Press **O** in Lokal to see the output in Finder.

| Key | What it does |
|---|---|
| Enter | Starts the selected project |
| ↑ ↓ | Choose a project |
| N | New project |
| O | Shows the project's output in Finder |
| S | Open the project without the sandbox, once, after a warning |
| B | Backs up your projects and their notes |
| T | Tor on or off |
| P | Performance mode on or off |
| M | Stops the AI model and frees its memory |
| V | Version history |
| U | Updates Lokal, when there is a new version |
| Q | Quits |

The model stays loaded when you close the window, so the next project opens faster. **M** stops it. The exception is a Tor session while [chats are saved to disk](#long-chats): then Lokal stops the model.

**Performance mode** gives the AI more of your Mac's memory. It quits your other apps, and first shows you which ones and asks. Terminal, Finder, and VPN, password, security and sync apps stay open. It may ask for your Mac password.

## In a chat

<p align="center">
  <img src="docs/chat.png" width="860" alt="A chat with the AI on the left. On the right the sidebar: the worm, the brain in its tank, the project's goal, the status list and how full the chat is">
</p>

Type what you want and press Enter. The sidebar shows what is going on:

| Box | What it shows |
|---|---|
| The worm | What the AI is doing. He reads while it thinks, trains or types while it works, and naps or scrolls on his phone while it waits for you |
| BRAIN | How big the project's notes are |
| GOAL | What the project is for. Click it for the whole goal and a summary of the chat |
| STATUS | Tor, methhead and performance mode, the Mac's memory, the model's speed and the AI's browser. Click Tor or Methhead to switch it |
| CONTEXT | How full the chat is. When it is full, the AI [sums it up](#long-chats) by itself and carries on |

| Type | What happens |
|---|---|
| `/projects`, or click Back to projects | Back to Lokal's window. A half-typed message is still there for 10 minutes |
| `/new` | A new chat in this project |
| `/sessions` | The project's earlier chats |
| `/methhead`, `/tor` | The same switches as in the sidebar |

The AI can also read pictures, such as screenshots, plans and scans. Put them in the project and name the file with an @ in front, such as `@plan.png`.

What the AI started in a project, such as a test server, stops when you leave the project or close the window.

<p align="center">
  <img src="docs/doomscroll.gif" width="405" alt="The worm lies next to a big phone and swipes through short clips with his tail">
</p>

## The project's brain

The AI keeps notes in each project's `brain` folder, and they grow with every task. In the sidebar the brain floats in a tank and grows with them. The line below it shows how big the notes are. They have no size limit, and the brain stops growing at 1,000,000 characters.

- **Search.** The AI can search the notes and everything said in the project's chats, also what came before a summary. Tor chats and other chats cannot search each other, and both can search the notes. A chat you delete leaves the search. Of a very long command output, only part may be kept.
- **Goal.** What stands under `## Goal` in the main note, `INDEX.md`, goes to each chat word for word after its first reply, and stays through summaries. To set it, tell the AI your goal and ask it to save it.
- **A short main note.** The AI reads `INDEX.md` when a chat starts. When it gets too long as the AI saves its notes, the oldest lines move word for word to `done.md`, `decisions.md` and `list.md` in the `notes` folder.

## Long chats

A chat is summed up when it reaches 200,000 tokens, the small pieces of text that the model counts in. On a Mac with less memory, that happens 26,000 tokens below its smaller limit. The full text stays in the project, and the AI can search it.

**Chats on disk.** The model has to read a chat again when it no longer holds it in memory, which takes minutes for a long one. Lokal can save chats to disk, so that they reopen without that wait. This needs a newer llama.cpp than Homebrew has today (1.2.0), so for now nothing extra is saved.

- The copies are in `~/Library/Caches/Lokal/chats`, up to 20 GB. The sandboxed AI cannot read them.
- Lokal saves them only if the disk has 30 GB free, counting what the copies already take.
- A copy can stay after you delete its project, until newer chats push it out.
- Copies made during a Tor session, or by a chat that began in one, are deleted when the session closes. For that, Lokal restarts the model before the session and stops it afterwards, so switching Tor takes longer. With another project open, this waits until you leave the last one. If the Mac shuts down first, they are deleted before the model starts again. The chats themselves stay in the project.

## Methhead mode

<p align="center">
  <img src="docs/methhead.png" width="860" alt="A chat in methhead mode: the AI works on the goal by itself, and the worm hammers away at a smoking computer">
</p>

Click Methhead in the sidebar, or type `/methhead`. Lokal shows the project's goal, you can change it, and Enter starts. The goal you confirm is written to the notes, and the run keeps to it even if the AI changes them. The AI works on it until it is met and asks you nothing. When something does not work, it writes that down as a dead end and looks for another way.

- It ends when the goal is met, when you click the switch again, or when you press esc.
- It keeps to the project's rules and makes nothing up to meet the goal. What only you can give, such as an approval, stays open: it is noted under Next in the project's notes, and the AI goes on with the rest.
- It takes every decision by itself, so read what it decided when you are back. The decisions are in the project's notes too.
- Your Mac stays awake meanwhile, though its screen may turn off. Leave a laptop open and plugged in.

## What the AI can reach

The AI works inside macOS's own sandbox, and the installer tests that sandbox on your Mac. The table holds unless you [open a project without it](#opening-without-the-sandbox).

| The AI can | The AI cannot |
|---|---|
| Read the project you opened | Read your home folder, other drives or other projects |
| Write into the project's `output` and `brain` folders | Change the files you gave it, or Lokal itself |
| Run commands and test servers | Open apps, change the Mac's settings, VPN or Wi-Fi, press keys, use the camera or the microphone, or stop your other programs |
| Use the internet, through its own browser and from the command line | Read your keychain, SSH keys, passwords saved by git, or Homebrew's databases |

Some things to know:

- **Keep passwords and keys out of a project.** The AI can read everything in it, and it can use the internet. A bad web page could trick it into passing something on.
- **The AI can reach servers that run on your Mac**, such as a test database without a password.
- **The model is an "uncensored" version of Qwen4.** It rarely refuses, so what you ask of it is your responsibility.
- **It makes mistakes, like every AI.** Read what it wrote before you rely on it.

What leaves your Mac: the web pages the AI opens and what it types there, what its commands send over the internet, the check for updates, and the installer's downloads. Lokal itself sends nothing about you or your projects.

**The browser** is [Obscura](https://github.com/h4ckf0r0day/obscura). It is separate from yours and forgets everything when you leave the project. It reports nothing to its maker and hides that a program drives it. The filter outside it uses the list of [StevenBlack/hosts](https://github.com/StevenBlack/hosts). No list catches every tracker, and a website can always record visits to its own pages. In Tor mode the programs the AI runs reach Tor through the same filter, so it refuses those addresses for them too.

## Opening without the sandbox

Some jobs need more than one project folder. Choose the project and press **S**. Lokal warns you first, and **Y** opens it. The sidebar then says SANDBOX OFF.

The AI can then do anything you can do on this Mac: read, change and delete your files (those in the project too), read saved passwords and keys, open apps, change settings and change Lokal itself. The folders with your Claude skills stay closed to it. Back up first.

- It counts for one opening. A Tor switch in that chat opens it again with the sandbox.
- The project's files and its earlier chats count too. Something bad that the AI read there before can then act with your rights.
- Accounts, sign-ins and other outside settings saved in the project's chat store are deleted first, as they could start programs. Lokal needs none. Chats and goals stay.
- Planned tasks (`/automation`) are paused, so that the AI does nothing before you type. They stay paused in the sandbox too. To start one again, open the project with the sandbox and type `/automation resume` and its name.
- Undo cannot go back to before that opening. Once you have left, it cannot undo what changed in it.
- Tor and methhead mode do not work with it.
- Programs that use a sandbox of their own still fail.
- What the AI starts through `open` or `launchctl` keeps running after you leave.

Afterwards Lokal compares its own files with how they were before. If some changed, it names them and says how to put them back. The page comes back at each start until the files are right, or you say the changes are yours. Updates wait until then. Lokal notices nothing that changed elsewhere on the Mac, and an AI without the sandbox could get around this check.

## Tor

Press **T** in Lokal, or click Tor in the sidebar of a chat. In a chat, the same chat closes and opens again in the new mode, with anything you had half typed. That takes a few seconds, or up to about a minute if Tor has to start.

**Tor** hides your IP address from the websites the AI opens. It is for authorised testing only.

- Each time a chat opens in Tor mode, it gets its own route through Tor. Two can still get the same exit address by chance.
- The window's title shows that address within half a minute of the first connection. It shows none while the chat has more than one.
- Turning Tor on closes ego lite, a browser that does not go through Tor.
- If Tor does not connect, the chat stays closed and Lokal tells you why.
- A command-line tool that ignores Tor cannot connect. It can still look up a website's name, which your internet provider may see. The AI's browser does not do that.
- Web windows and background downloads that macOS runs for a program are blocked too, as they went past Tor.
- The AI can still reach servers on this Mac, also at the Mac's own network address. One that passes traffic on, such as a proxy of your own, goes past Tor.
- The AI still sees what was said in the chat before, and could pass it on to a website. For anything sensitive, start a new chat in Tor mode.
- Chats started in Tor mode and other chats are kept in two lists. A chat you switched stays in its own list, and the project keeps using that list until you close Lokal or press T.

Turning Tor off asks you first, in Lokal's own window where the AI cannot answer. The Tor switch in a chat needs a window of at least 80 x 24 characters when Lokal opens.

## Backup

Press **B** in Lokal and drag in a folder, best on another drive. It copies your projects and their notes, new and changed files only. Chats, their saved copies and the model are left out.

## Updates

When Lokal opens it asks GitHub whether there is a new version. If there is, it shows what is new and asks before it updates. This check does not go through Tor. Press **V** for the version history, or read [CHANGELOG.md](CHANGELOG.md).

`brew upgrade` updates the tools and the `lokal` command. Lokal itself updates from its own window.

## When something goes wrong

| What you see | What helps |
|---|---|
| Lokal does not open, or something is missing | Run the `curl` line under [Install](#install) again. It repairs what is missing and leaves your projects alone |
| "The update did not finish" | The same line. Copies from before 24/12/2026 19:30 need it once |
| "A proxy on this Mac is on" | Lokal looks for this when it opens, when you leave a project and when you press **Q**. Press **Y** to turn the proxy off, unless you run it yourself |
| "Make the window bigger" | Lokal needs 80 x 24 characters |
| The model does not start | Quit other big apps, or turn on performance mode. The model's own messages are in `~/Library/Logs/Lokal/model.log` |
| "port 8080 is held by" another program | Quit that program. The model needs this port |
| "another session's browser is running" | One chat at a time in each mode. Close the other window |
| The installer cannot reach the Desktop | System Settings > Privacy & Security > Files and Folders: allow Terminal, then run the same line again |

Anything else: [open an issue](https://github.com/BananaStems/lokal/issues). Leave out passwords, tokens and names from your projects.

## Uninstall

1. Copy what you want to keep out of `~/Lokal/projects`, or press **B** for a backup.
2. Press **M** in Lokal to stop the model, then **Q**. If you used Tor mode, stop Tor with `brew services stop tor`.
3. With Homebrew: `brew uninstall lokal`. This removes the `lokal` command, and the tools that came with it and that nothing else needs.
4. Move the folder `Lokal` in your home folder to the Trash. It holds your projects, chats and the model.
5. Move these to the Trash too: `Lokal` on your Desktop, and the `Lokal` folders in `~/Library/Application Support`, `~/Library/Caches` and `~/Library/Logs`.

If you keep Tor for something else, you can also remove the lines `ControlPort 9051`, `CookieAuthentication 1` and `MaxCircuitDirtiness 3600` that the installer added to `/opt/homebrew/etc/tor/torrc`.

## For developers

| Where | What |
|---|---|
| `install.sh` | The installer |
| `scripts/launch`, `scripts/dash/` | Lokal's window |
| `scripts/start.sh`, `scripts/serve.sh` | Start a project, start the model |
| `scripts/agent.sh`, `scripts/agent.sb`, `scripts/agent-tor.sb` | Start OpenCode in its sandbox, and the sandbox's rules |
| `scripts/opencode/plugins/lokal-status/` | The sidebar: the worm, the brain, the goal, methhead mode |
| `scripts/brain-search/` | The AI's search of notes and chats |
| `scripts/brain-check.sh`, `scripts/brain-fit.sh`, `scripts/hooks/` | Keep `INDEX.md` short when the AI saves its notes |
| `scripts/tor-browser`, `scripts/browser-filter.py`, `scripts/trackers/` | The AI's browser and its filter |
| `scripts/project/AGENTS.md` | The rules the AI works by in a project |
| `skills/` | The AI's skills, see [skills/README.md](skills/README.md) |
| `tests/` | The tests |

`projects/`, `models/`, `brain/` and `work/` are yours: git ignores them.

Lokal 1.5 is tested with OpenCode 2.5.1 and 2.6.7, and with llama.cpp 1.2.0 and b13710. The tests use stand-ins for the model and the internet, and need the tools the installer brings:

```
for t in tests/*.test.*; do
  case $t in *.sh) bash "$t" ;; *.py) python3 "$t" ;; *.ts) node "$t" ;; esac || echo "FAILED: $t"
done
```

## Made with

[OpenCode](https://opencode.ai) (the agent), [llama.cpp](https://github.com/ggml-org/llama.cpp) (runs the model), [Swift Qwen4 35B Heretic](https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF) (the model, Apache 2.0), [Obscura](https://github.com/h4ckf0r0day/obscura) (the browser, Apache 2.0), [Tor](https://www.torproject.org) and [StevenBlack/hosts](https://github.com/StevenBlack/hosts) (the tracker list, MIT; some lists inside it are for non-commercial use only, see the notes in `scripts/trackers/hosts`).

Lokal itself has no licence yet.
