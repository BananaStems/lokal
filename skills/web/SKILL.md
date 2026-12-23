---
name: web
description: "How to open web pages in the headless Chrome that is already running, port 9222 in Tor mode and 9223 in open mode (the rules call this scripts/tor/BROWSER.md): load it before any web task."
---
# Driving the browser in Tor mode

A headless Chrome is already running, with every connection routed through Tor. Drive it with
`puppeteer-core` over the Chrome DevTools Protocol. `NODE_PATH` is set, so `require` finds it.

Open mode (no Tor): the headless Chrome listens on port 9223 with direct internet access and images on; connect with `browserURL: "http://127.0.0.1:9223"` and the same code.

Connect to the running browser (do not launch your own):

    node -e '
    const pp = require("puppeteer-core");
    (async () => {
      const b = await pp.connect({ browserURL: "http://127.0.0.1:9222" });
      const p = (await b.pages())[0] || await b.newPage();
      await p.setRequestInterception(true);   // fonts and media are dead weight over Tor
      p.on("request", r => ["font", "media"].includes(r.resourceType()) ? r.abort() : r.continue());
      await p.goto("https://example.com", { waitUntil: "domcontentloaded" });
      console.log(await p.title());
      // await p.type("#user", "..."); await p.click("#go"); await p.screenshot({ path: "output/shot.png" });
      await b.disconnect();   // disconnect, do not close: the browser is shared across steps
    })();'

Rules:
- Images are off in Tor mode; screenshots show empty boxes.
- Targets must be publicly reachable (Tor cannot reach localhost) and ones you own or are authorised to test.
- The exit IP varies and may already be blocklisted; a block or challenge is about the exit, not the app.
- If a CAPTCHA or bot check appears, report it. Never attempt to solve it.
- Never use ego-browser in Tor mode; it is not routed through Tor.
