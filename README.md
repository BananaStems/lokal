# Lokal

Lokal is a local AI-agent setup for Apple Silicon Macs. The model runs on your machine, so your work stays on your machine.

## Requirements

- Apple Silicon Mac
- 32 GB RAM
- 40 GB free disk
- macOS 13 or later

## Install

```
curl -fsSL https://raw.githubusercontent.com/BananaStems/lokal/stable/install.sh | bash
```

The installer asks one or two questions, and for your Mac password if Homebrew is missing. Stay until the model download starts (about 31 GB). At the end, double-click Lokal on your Desktop and press N to make your first project.

## Updates

When Lokal opens it asks GitHub whether there is a new version. If there is, it shows what is new and asks before it updates. This check does not go through Tor and sends nothing about you or your projects. If Lokal does not open, run the install line again.

Press V in Lokal, or read [CHANGELOG.md](CHANGELOG.md), for the version history.

## Web pages

The AI has its own browser, [Obscura](https://github.com/h4ckf0r0day/obscura), separate from yours: it has none of your logins, and forgets everything when you leave the project. It reports nothing to its maker, hides that a program drives it, and blocks known trackers. A filter outside the browser refuses about 92,000 tracker and advertising addresses ([StevenBlack/hosts](https://github.com/StevenBlack/hosts), MIT licence; some lists inside it are for non-commercial use only, see the notes in `scripts/trackers/hosts`). No list catches every tracker, and a website can always record visits to its own pages.

## ngrok

Press K in Lokal to save an ngrok token. Projects can then open a tunnel when you ask, which puts a program on your Mac on a public address. Leaving the project closes it.

In Tor mode the tunnel goes through Tor, so ngrok does not see your IP address. It still sees your ngrok account, this Mac's name and a code made from its hardware address. ngrok's documentation says that using a proxy needs its Pay-as-you-go plan; without it you may see ERR_NGROK_9009.

Make a separate token for Lokal at dashboard.ngrok.com. The AI can read it, so a bad web page could trick it into giving it away. If that happens, delete that token there. ngrok itself is not part of the installer: `brew install ngrok`.

## Methhead mode

Click Methhead in the sidebar, or type `/methhead`. Lokal shows the project's goal, you can change it, and Enter starts. The AI then works on it until it is met and asks you nothing. When something does not work it writes that down as a dead end and looks for another way.

- It ends when the goal is met, when you click the switch again, or when you press esc.
- It keeps to the project's rules. What only you can do goes under Next in the project's notes, and it carries on with the rest.
- It takes every decision by itself, so read what it decided when you are back. The decisions are in the project's notes too.
- Your Mac stays awake meanwhile, though its screen may turn off. Leave a laptop open and plugged in.

## The project's brain

The AI keeps notes in each project's `brain` folder, and they grow with every task. In the sidebar a brain floats in a tank. It grows with the notes, and at 40,000 characters it is swollen; the line below it shows how many there are. Click it at any time and the AI sorts the notes into one file per topic and drops repeats. In methhead mode this happens by itself.

The notes as they were are saved first, in the history of the `brain` folder. If something is missing afterwards, ask the AI to bring it back from there.

## Switches inside a chat

Click Tor or ngrok in the sidebar, or type `/tor` or `/ngrok`. The chat closes and opens again in the new mode, with anything you had half typed. That takes a few seconds, or up to about a minute if Tor has to start.

- Turning Tor off, or ngrok on, asks you first, in Lokal's own window where the AI cannot answer. With no ngrok token saved, Lokal asks for one and saves it for every project.
- Everything the AI started in the project stops, such as test servers and tunnels. This also happens when you leave a project or close the window. Ask the AI to start them again.
- The browser starts again, empty.
- If Tor does not connect, the chat stays closed and Lokal tells you why.
- Turning Tor on closes ego lite, which does not go through Tor.
- In Tor mode the AI still sees what was said in the chat before, and could pass it on to a website. For anything sensitive, start a new chat in Tor mode.
- Chats started in Tor mode and other chats are kept in two lists. A chat you switched stays in its own list, and the project keeps using that list until you close Lokal or press T.
- With ngrok off, the AI is no longer given your token, but it may have kept a copy. Only deleting the token at dashboard.ngrok.com cancels it. The switch stays off until you turn it on again, save a token with K, or open Lokal again.

The switches need a window of at least 80 x 24 characters when Lokal opens.

## Backup

Press B in Lokal and drag in a folder, best on another drive. It copies your projects and their notes, new and changed files only. Chats and the model are left out.

## Tor mode

Tor mode is for authorised testing only.
