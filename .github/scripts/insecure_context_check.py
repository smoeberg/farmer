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
chrome = subprocess.Popen(
    [
        "google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu",
        "--remote-debugging-port=9333", "--remote-allow-origins=*",
        "--user-data-dir=/tmp/insecure_check_profile", "about:blank",
    ],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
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
    n = [0]
    logs = []

    def cmd(method, **params):
        n[0] += 1
        ws.send(json.dumps({"id": n[0], "method": method, "params": params}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("method") == "Runtime.consoleAPICalled":
                logs.append(" ".join(
                    str(a.get("value", a.get("description", "")))
                    for a in msg["params"]["args"]
                ))
            if msg.get("method") == "Runtime.exceptionThrown":
                details = msg["params"]["exceptionDetails"]
                logs.append("EXC " + json.dumps(
                    details.get("exception", {}).get("description", details.get("text", ""))
                )[:500])
            if msg.get("id") == n[0]:
                return msg.get("result")

    def ev(expr):
        result = cmd(
            "Runtime.evaluate",
            expression=expr,
            awaitPromise=True,
            returnByValue=True,
        )
        return result.get("result", {}).get("value")

    def wait_for(expr, description, timeout=30):
        deadline = time.monotonic() + timeout
        last_value = None
        while time.monotonic() < deadline:
            last_value = ev(expr)
            if last_value:
                return last_value
            time.sleep(0.25)
        sys.exit(f"Timed out waiting for {description}; last value: {last_value!r}")

    cmd("Runtime.enable")
    cmd("Page.enable")
    cmd("Page.navigate", url=base + "/web/login")
    wait_for(
        "!!document.querySelector('input[name=login]') && !!document.querySelector('input[name=password]')",
        "Odoo login form",
    )
    ev("""
        document.querySelector('input[name=login]').value = 'admin';
        document.querySelector('input[name=password]').value = 'admin';
        document.querySelector('form').submit();
        true;
    """)
    wait_for(
        "location.pathname !== '/web/login' && !!document.body",
        "successful Odoo login redirect",
    )
    wait_for(
        "!!(window.odoo && window.odoo.loader && window.odoo.loader.modules)",
        "Odoo JavaScript module loader",
    )
    wait_for(
        "!!window.odoo.loader.modules.get('@web/core/assets')",
        "Odoo web asset module",
    )

    print(
        "url:", ev("location.href"),
        "secure:", ev("window.isSecureContext"),
        "clipboard:", ev("!!navigator.clipboard"),
    )
    result = ev("""(async () => {
        try {
            const assets = window.odoo.loader.modules.get("@web/core/assets");
            if (!assets || typeof assets.loadBundle !== "function") {
                return "web asset module has no loadBundle export";
            }
            await assets.loadBundle("web_tour.interactive");
            const tour = window.odoo.loader.modules.get(
                "@web_tour/tour_interactive/tour_interactive"
            );
            return tour && tour.TourInteractive
                ? "TourInteractive OK"
                : "TourInteractive MISSING";
        } catch (error) {
            return "error " + (error && error.stack ? error.stack : String(error));
        }
    })()""")
    print("result:", result)

    time.sleep(1)
    cmd("Runtime.evaluate", expression="1")
    for line in logs:
        if any(term in line.lower() for term in ("clipboard", "writetext", "failed", "error")):
            print("LOG", line[:500])

    if ev("window.isSecureContext") is not False:
        sys.exit("not an insecure context - use the host's network address, not localhost")
    sys.exit(0 if result == "TourInteractive OK" else 1)
finally:
    chrome.kill()
