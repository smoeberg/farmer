"""Opens the web client over plain HTTP on a non-localhost address (an insecure browser
context, as on a server reached by its IP) and checks that the interactive tour bundle
loads. Odoo 20 fails there without farm_core's clipboard fallback."""
import json
import subprocess
import sys
import time
import urllib.request

import websocket

base = sys.argv[1]
chrome = subprocess.Popen(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--remote-debugging-port=9333", "--remote-allow-origins=*",
                           "--user-data-dir=/tmp/insecure_check_profile", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    tabs = None
    last_error = None
    for _ in range(100):
        if chrome.poll() is not None:
            sys.exit(f"Chrome exited before DevTools was ready (exit {chrome.returncode})")
        try:
            with urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=1) as response:
                tabs = json.load(response)
            if any(t.get("type") == "page" for t in tabs):
                break
        except Exception as exc:
            last_error = repr(exc)
        time.sleep(0.2)
    page_tabs = [t for t in (tabs or []) if t.get("type") == "page"]
    if not page_tabs:
        sys.exit(f"Chrome DevTools did not expose a page after 20s; last error: {last_error}")
    ws = websocket.create_connection(page_tabs[0]["webSocketDebuggerUrl"], timeout=10)
    n = [0]; logs = []
    def cmd(method, **params):
        n[0] += 1; ws.send(json.dumps({"id": n[0], "method": method, "params": params}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("method") == "Runtime.consoleAPICalled":
                logs.append(" ".join(str(a.get("value", a.get("description", ""))) for a in msg["params"]["args"]))
            if msg.get("method") == "Runtime.exceptionThrown":
                logs.append("EXC " + json.dumps(msg["params"]["exceptionDetails"].get("exception", {}).get("description", ""))[:300])
            if msg.get("id") == n[0]:
                return msg.get("result")
    def ev(expr):
        r = cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        return r.get("result", {}).get("value")
    cmd("Runtime.enable"); cmd("Page.enable")
    cmd("Page.navigate", url=base + "/web/login"); time.sleep(4)
    ev("document.querySelector('input[name=login]').value='admin';document.querySelector('input[name=password]').value='admin';document.querySelector('form').submit();1")
    time.sleep(8)
    print("url:", ev("location.href"), "secure:", ev("window.isSecureContext"), "clipboard:", ev("!!navigator.clipboard"))
    result = ev("""(async () => { try {
        const { loadBundle } = odoo.loader.modules.get("@web/core/assets");
        await loadBundle("web_tour.interactive");
        const m = odoo.loader.modules.get("@web_tour/tour_interactive/tour_interactive");
        return m && m.TourInteractive ? "TourInteractive OK" : "TourInteractive MISSING";
    } catch (e) { return "error " + e; } })()""")
    print("result:", result)
    time.sleep(1); cmd("Runtime.evaluate", expression="1")
    for l in logs:
        if "clipboard" in l.lower() or "writeText" in l or "failed" in l.lower():
            print("LOG", l[:250])
    if ev("window.isSecureContext") is not False:
        sys.exit("not an insecure context - use the host's network address, not localhost")
    sys.exit(0 if result == "TourInteractive OK" else 1)
finally:
    chrome.kill()
