/** @odoo-module ignore **/
// Browsers expose navigator.clipboard only in a secure context (HTTPS or localhost).
// Odoo 20's web_tour reads navigator.clipboard.writeText when its interactive bundle
// loads; over plain HTTP that throws and the guided tours fail with "Cannot destructure
// property 'TourInteractive'". Provide a small fallback so the web client keeps working
// (copy buttons then use document.execCommand). Use HTTPS in production anyway.
(function () {
    "use strict";
    const nav = window.navigator;
    if (nav.clipboard) {
        return;
    }
    function copyText(text) {
        const area = document.createElement("textarea");
        area.value = String(text);
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        let ok = false;
        try {
            ok = document.execCommand("copy");
        } catch {
            ok = false;
        }
        document.body.removeChild(area);
        return ok ? Promise.resolve() : Promise.reject(new Error("Clipboard is not available over HTTP"));
    }
    const unavailable = () => Promise.reject(new Error("Clipboard is not available over HTTP"));
    Object.defineProperty(nav, "clipboard", {
        configurable: true,
        value: {
            writeText: copyText,
            write: unavailable,
            readText: unavailable,
            read: unavailable,
            addEventListener() {},
            removeEventListener() {},
        },
    });
})();
