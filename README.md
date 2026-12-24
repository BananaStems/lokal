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

The installer pauses once for your Mac password.

## Updates

When Lokal opens it asks GitHub whether there is a new version. If there is, it shows what is new and asks before it updates. This check does not go through Tor and sends nothing about you or your projects. If Lokal does not open, run the install line again.

Press V in Lokal, or read [CHANGELOG.md](CHANGELOG.md), for the version history.

## Web pages

The AI has its own browser, [Obscura](https://github.com/h4ckf0r0day/obscura), separate from yours: it has none of your logins, and forgets everything when you leave the project. It reports nothing to its maker, hides that a program drives it, and blocks known trackers. A filter outside the browser refuses about 92,000 tracker and advertising addresses ([StevenBlack/hosts](https://github.com/StevenBlack/hosts), MIT licence). No list catches every tracker, and a website can always record visits to its own pages.

## ngrok

Press K in Lokal to save an ngrok token. Projects can then open a tunnel when you ask, which puts a program on your Mac on a public address. Leaving the project closes it.

In Tor mode the tunnel goes through Tor, so ngrok does not see your IP address. It still sees your ngrok account, this Mac's name and a code made from its hardware address. ngrok's documentation says that using a proxy needs its Pay-as-you-go plan; without it you may see ERR_NGROK_9009.

Make a separate token for Lokal at dashboard.ngrok.com. The AI can read it, so a bad web page could trick it into giving it away. If that happens, delete that token there. ngrok itself is not part of the installer: `brew install ngrok`.

## Switches inside a chat

Click Tor or ngrok in the sidebar, or type `/tor` or `/ngrok`. The chat closes and opens again in the new mode, with anything you had half typed. That takes a few seconds, or up to about 30 if Tor has to start.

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
