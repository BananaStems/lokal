# Version history

Newest first. The top version is the one people are offered when they open Lokal.

## 1.5 - 26/12/2026
- ngrok is gone, and its saved token is deleted from this Mac. Delete the token at dashboard.ngrok.com too: only that cancels it.
- The AI can no longer change the Mac's network settings, VPN or Wi-Fi. A proxy it had set could cut the whole Mac off.
- Lokal looks for a proxy left on that points at this Mac, and offers to turn it off.
- Press S to open a project once without the sandbox. Afterwards Lokal checks its own files.
- Tor mode: each opening of a chat has its own route, command-line downloads go through the tracker filter, and macOS's web windows and background downloads can no longer go past Tor.
- The AI in a normal chat can no longer read or change the project's Tor chats, and the other way round.
- The AI can search its notes and everything said in the project's chats, also before a summary.
- The project's goal goes to every chat word for word, also after a summary. Methhead mode keeps to the goal you confirm.
- The main note, INDEX.md, stays short by itself: its oldest lines move word for word into other notes.
- The clean-up of the brain and its 40K limit are gone.
- A chat is summed up at 200,000 tokens, or earlier on a Mac with less memory.
- With a newer llama.cpp than Homebrew has today, long chats are saved to disk and reopen without the wait. Copies from Tor sessions are deleted.
- Lokal also works with OpenCode 2.6.7.

## 1.4 - 24/12/2026
- Lokal can be installed with Homebrew: brew install bananastems/tap/lokal, then type lokal. If you have Lokal already, this adds the lokal command to it.
- The guide on GitHub is new, with pictures of the app and help for when something goes wrong.
- The brain in the sidebar is calm: a still picture with room around it, and a short bob now and then.
- The worm scrolls short clips on a big phone beside him.
- Methhead mode makes nothing up to meet the goal. What only you can give, such as an approval, stays open and is noted for you.
- Shell scripts with text blocks (here-documents) no longer fail in a project's folder.
- If this update stops with "did not finish", run the install line from GitHub once. Only copies from before 24/12/2026 19:30 need that.

## 1.3 - 24/12/2026
- Lokal checks for a new version when it opens, shows what is new and asks before it updates.
- Press V for the version history.
- New browser for the AI: Obscura replaces Chrome. It reports nothing to its maker, blocks known trackers, and opens some sites that turned Chrome away. Updating downloads about 71 MB. Your own Chrome is not touched.
- Leaving a project brings you back to Lokal, so you can open another one. A half-typed message is still there if you return within 10 minutes.
- The sidebar is wider and shows the project's goal, its status and how full the chat is.
- Methhead mode: the AI works on the project's goal until it is met and asks you nothing. Click Methhead in the sidebar, or type /methhead.
- A brain floats in a tank in the sidebar and grows with the project's notes. Click it and the AI sorts them and drops repeats.
- The worm in the sidebar has more room and a life of his own: books, a treadmill, weights, a computer, naps and his phone.
- The sidebar's STATUS lists the AI's connectors, such as its browser.
- Turn Tor and ngrok on or off inside a chat: click them in the sidebar, or type /tor or /ngrok. The same chat opens again in the new mode.
- Everything the AI started in a project, such as a test server, now stops when you leave it or close the window.
- Press B to back up your projects and their notes to another drive.
- Press O to show a project's output in Finder.
- Press K to save an ngrok token. Projects can then open a public tunnel when you ask, through Tor in Tor mode, and leaving the project closes it.
- Performance mode names the apps it will quit and asks first.
- The model download uses less memory, and one that stopped goes on even when the disk has less than 40 GB left.
- The AI can no longer stop your other programs, press keys, use the camera or the microphone, or read passwords saved by git and the databases of Homebrew.
- Opening a project while the model still loads waits for it.
- If you close the window in performance mode, Low Power Mode comes back the next time you open Lokal.

## 1.2 - 23/12/2026
- New AI model: Swift Heretic. Updating to it downloads about 31 GB.
- Lokal offers to download the model when it is missing.
- The installer says when the old model can be deleted, which frees about 31 GB.

## 1.1 - 23/12/2026
- The AI model runs hidden and stays on when you close the window. Press M to stop it.
- New look for the Lokal window and the desktop icon.
- A new chat starts in seconds.
- The model can read images.
- Tor mode: web pages can no longer reach programs on your Mac, and the browser history is deleted when a session ends.
- Security skills load only in projects with pentest in the name.

## 1.0 - 21/12/2026
- First release.
- The AI cannot read your home folder, only the project it is working on.
- Tor mode and open mode keep separate chats.
- Each project has its own Python packages.
