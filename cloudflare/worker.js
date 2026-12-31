// Passcode lock. Runs before every file: nothing but the two install icons is sent without a valid sign-in.
// The passcode is a Cloudflare secret called PASSCODE. It is never in this code. If it's missing or short, everything stays shut.
const DAYS = 180, MIN = 12, NAME = "__Secure-myapps";
const enc = new TextEncoder();
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, "0")).join("");
async function sign(secret, text) {
  const k = await crypto.subtle.importKey("raw", enc.encode(secret), {name: "HMAC", hash: "SHA-256"}, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", k, enc.encode(text)));
}
function same(a, b) { let d = a.length ^ b.length; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ (b.charCodeAt(i) || 0); return d === 0; }
async function signedIn(req, secret) {
  for (const c of (req.headers.get("Cookie") || "").split(/;\s*/)) {
    if (!c.startsWith(NAME + "=")) continue;
    const [exp, sig] = c.slice(NAME.length + 1).split(".");
    if (/^\d+$/.test(exp || "") && +exp > Date.now() && sig && same(await sign(secret, "session|" + exp), sig)) return true;
  }
  return false;
}
const SAFE = {"X-Robots-Tag": "noindex, nofollow", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"};
function page(msg, status, form = true) {
  return new Response(`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Locked</title><style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0d0f13;color:#f1ede4;font:16px/1.4 system-ui,sans-serif}form{width:min(320px,88vw)}label{display:block;margin:0 0 8px;font-weight:600}
input,button{width:100%;padding:14px;border-radius:12px;font:inherit}input{background:#181c23;color:inherit;border:1px solid #3a4250}button{margin-top:12px;border:0;background:#f2d230;color:#16130a;font-weight:700}p{color:#ff9a9e;min-height:1.4em}</style></head><body><form method="post">
${form ? '<label for="p">Passcode</label><input id="p" name="passcode" type="password" autocomplete="current-password" required autofocus><button>Open</button>' : ""}<p role="alert">${msg}</p></form></body></html>`,
    {status, headers: {...SAFE, "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"}});
}
// Timer: Cloudflare wakes this at 03:18 and 04:18 UTC, and 17:13 and 18:13 UTC (wrangler.jsonc); whichever is 4:18 am or
// 6:13 pm Irish time (summer or winter) asks GitHub to run Goalscraper: the morning makes the new list, the evening fetches
// results so far. GitHub's own schedule is the backup; the three-hourly results checks stay on GitHub's schedule.
const HOURS = [4, 18];
const RUN = "https://api.github.com/repos/realgeorgiawells/gs-15JT11po2026/actions/workflows/goalscraper.yml/dispatches";
async function timer(time, env) {
  const hour = +new Intl.DateTimeFormat("en-GB", {timeZone: "Europe/Dublin", hour: "2-digit", hourCycle: "h23"}).format(new Date(time));
  if (!HOURS.includes(hour)) return "not now";
  if (!env.GITHUB_TOKEN) throw new Error("GITHUB_TOKEN isn't set");
  const r = await fetch(RUN, {method: "POST", body: JSON.stringify({ref: "main", inputs: {mode: "timer"}}),
    headers: {authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: "application/vnd.github+json", "user-agent": "goalscraper-timer"}});
  if (!r.ok) throw new Error(`GitHub said ${r.status}`);      // shows as failed under the project's cron events
  return "started";
}

export default {
  scheduled: (event, env) => timer(event.scheduledTime, env),
  async fetch(req, env) {
    const url = new URL(req.url), secret = (env.PASSCODE || "").trim();
    if (secret.length < MIN) return page(`Not set up yet: the passcode is missing or shorter than ${MIN} characters.`, 503, false);
    if (/^\/icons\/(icon|maskable)-\d+\.png$/.test(url.pathname) && req.method === "GET") return env.ASSETS.fetch(req);
    if (req.method === "POST") {
      const o = req.headers.get("Origin");
      if (o && o !== "null" && new URL(o).host !== url.host) return page("Try again.", 403);
      if (env.TRIES && !(await env.TRIES.limit({key: req.headers.get("CF-Connecting-IP") || "x"})).success) return page("Too many tries. Wait a minute.", 429);
      let given = ""; try { given = String((await req.formData()).get("passcode") || "").trim(); } catch (e) {}
      if (!same(await sign(secret, "check|" + given), await sign(secret, "check|" + secret))) return page("That's not the passcode.", 401);
      const exp = Date.now() + DAYS * 864e5, h = url.hostname.split(".");
      // one sign-in for all your apps: they share <account>.workers.dev
      const dom = url.hostname.endsWith(".workers.dev") && h.length >= 4 ? "; Domain=" + h.slice(-3).join(".") : "";
      return new Response(null, {status: 303, headers: {...SAFE, "Cache-Control": "no-store", Location: url.pathname,
        "Set-Cookie": `${NAME}=${exp}.${await sign(secret, "session|" + exp)}; Path=/; Max-Age=${DAYS * 86400}; HttpOnly; Secure; SameSite=Lax${dom}`}});
    }
    if (!(await signedIn(req, secret))) return page("", 401);
    const r = await env.ASSETS.fetch(req), out = new Response(r.body, r);
    for (const [k, v] of Object.entries(SAFE)) out.headers.set(k, v);
    out.headers.set("Cache-Control", "private, no-cache");
    return out;
  }
};
