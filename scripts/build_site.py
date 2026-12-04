#!/usr/bin/env python3
"""Build the public Glean Commons website from the repo itself.

Reads commons.json, catalog.json, the ledger, every cells/*/tools.json,
variants/shared, anchors/stamps, and dashboard/index.html. Writes a static
site to site/public/:

  index.html              what the commons is, with live counts
  catalog/index.html      every project, searchable
  cells/<id>/index.html   one page per project: ancestry, tools, how to change
  tools/index.html        every callable tool across the commons
  ledger/index.html       the hash-linked contribution chain
  connect/index.html      how to point an AI at the commons
  dashboard/index.html    the existing dashboard, with a way back
  llms.txt, catalog.json, catalog.txt, commons.json, contributions.json
  sitemap.xml, robots.txt, 404.html, .nojekyll

Deterministic: same repo in, same bytes out. No wall-clock, no network, no
third-party asset. The Pages workflow builds and deploys it; the output is
not committed.

Stdlib only. Usage (from the repo root):
  python3 scripts/build_site.py [--out DIR] [--base-url URL]
"""

from __future__ import annotations

import html
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "public"
TEMPLATE = ROOT / "site" / "template.html"
REPO = "https://github.com/pistoljosh-ai/Glean-Commons"
BASE_URL = "https://pistoljosh-ai.github.io/Glean-Commons"

sys.path.insert(0, str(ROOT / "ledger"))
import verify  # noqa: E402  (ledger/verify.py)

NAV = [
    ("", "Home", "index.html"),
    ("catalog", "Catalog", "catalog/index.html"),
    ("tools", "Tools", "tools/index.html"),
    ("vision", "Vision", "vision/index.html"),
    ("ledger", "Ledger", "ledger/index.html"),
    ("dashboard", "Dashboard", "dashboard/index.html"),
    ("connect", "Use it", "connect/index.html"),
]

e = html.escape


def blob(*parts: object) -> str:
    """Lowercased searchable text for client-side filtering."""
    out: list[str] = []
    for p in parts:
        if p is None:
            continue
        if isinstance(p, (list, tuple)):
            out.extend(str(x) for x in p)
        else:
            out.append(str(p))
    return e(" ".join(out).lower().replace('"', " "))


def gh(path: str) -> str:
    return f"{REPO}/blob/main/{path.rstrip('/')}" if path not in (".", "") else REPO


def short(h: str, n: int = 12) -> str:
    return (h or "")[:n]


# ---------------------------------------------------------------- data


def vision_line() -> str:
    """The repo's own one-sentence statement: the first blockquote in README.md."""
    readme = ROOT / "README.md"
    if readme.exists():
        for line in readme.read_text(encoding="utf-8").splitlines():
            if line.startswith("> ") and len(line) > 40:
                return line[2:].strip()
    return ""


def load() -> dict:
    def j(rel: str) -> dict:
        return json.loads((ROOT / rel).read_text(encoding="utf-8"))

    commons = j("commons.json")
    catalog = j("catalog.json")
    ledger = j("ledger/contributions.json")

    tools: list[dict] = []
    for tj in sorted((ROOT / "cells").glob("*/tools.json")):
        spec = json.loads(tj.read_text(encoding="utf-8"))
        cell = spec.get("cell") or tj.parent.name
        for t in spec.get("tools", []):
            tools.append({**t, "cell": cell})
    tools.sort(key=lambda t: (t.get("job", ""), t["name"]))

    shared = sorted(p.name for p in (ROOT / "variants" / "shared").glob("*/*.json"))
    stamps = sorted(p.name for p in (ROOT / "anchors" / "stamps").glob("*.ots"))

    jobs: list[dict] = []
    data = ROOT / "dashboard" / "data.json"
    if data.exists():
        jobs = json.loads(data.read_text(encoding="utf-8")).get("jobs", [])

    led_err, com_err = verify.verify_ledger(), verify.verify_commons()

    return {
        "vision": vision_line(),
        "commons": commons,
        "catalog": catalog,
        "ledger": ledger,
        "projects": catalog["projects"],
        "by_id": {p["id"]: p for p in catalog["projects"]},
        "entries": ledger["entries"],
        "tools": tools,
        "shared": shared,
        "stamps": stamps,
        "jobs": jobs,
        "ledger_errors": led_err,
        "commons_errors": com_err,
    }


# ---------------------------------------------------------------- shell


def render(d: dict, depth: int, key: str, title: str, desc: str, body: str, rel: str) -> None:
    prefix = "../" * depth
    nav = []
    for nkey, label, href in NAV:
        cur = ' aria-current="page"' if nkey == key else ""
        nav.append(f'<a href="{prefix}{href}"{cur}>{e(label)}</a>')
    nav.append(f'<a class="ext" href="{REPO}">GitHub</a>')

    tip = short(d["ledger"].get("tip_hash", ""))
    n_err = len(d["ledger_errors"]) + len(d["commons_errors"])
    state = (
        f'Chain verified · {len(d["entries"])} entries · tip <code>{tip}</code>'
        if n_err == 0
        else f'Chain reports {n_err} problem(s) · tip <code>{tip}</code>'
    )

    page = TEMPLATE.read_text(encoding="utf-8")
    for a, b in (
        ("__TITLE__", e(title)),
        ("__DESC__", e(desc)),
        ("__NAV__", "".join(nav)),
        ("__BODY__", body),
        ("__PREFIX__", prefix),
        ("__REPO__", REPO),
        ("__FOOTER_STATE__", state),
    ):
        page = page.replace(a, b)

    dest = OUT / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(page, encoding="utf-8")


def crumb(prefix: str, *trail: tuple[str, str]) -> str:
    bits = [f'<a href="{prefix}index.html">Home</a>']
    for label, href in trail:
        bits.append(f'<a href="{href}">{e(label)}</a>' if href else e(label))
    return '<p class="crumb">' + " / ".join(bits) + "</p>"


def pills(*items: tuple[str, str]) -> str:
    out = [f'<span class="pill {cls}">{e(text)}</span>' for text, cls in items if text]
    return '<div class="pills">' + "".join(out) + "</div>" if out else ""


def tile(value: object, label: str) -> str:
    return f'<div class="tile"><div class="v">{e(str(value))}</div><div class="l">{e(label)}</div></div>'


SEARCH_JS = """
<script>
(function () {
  var box = document.getElementById('q');
  if (!box) return;
  var items = Array.prototype.slice.call(document.querySelectorAll('[data-text]'));
  var count = document.getElementById('qcount');
  var groups = Array.prototype.slice.call(document.querySelectorAll('[data-group]'));
  function run() {
    var terms = box.value.toLowerCase().split(/\\s+/).filter(Boolean);
    var shown = 0;
    items.forEach(function (el) {
      var hay = el.getAttribute('data-text');
      var hit = terms.every(function (t) { return hay.indexOf(t) !== -1; });
      el.classList.toggle('hidden', !hit);
      if (hit) shown++;
    });
    groups.forEach(function (g) {
      var any = g.querySelector('[data-text]:not(.hidden)');
      g.classList.toggle('hidden', !any);
    });
    if (count) count.textContent = shown + ' of ' + items.length + (shown === 1 ? ' match' : ' matches');
  }
  box.addEventListener('input', run);
  var p = new URLSearchParams(location.search).get('q');
  if (p) { box.value = p; }
  run();
})();
</script>
"""


# ---------------------------------------------------------------- markdown


def inline(s: str) -> str:
    import re

    s = e(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", s)
    s = s.replace("&quot;", '"')
    return s


def slug(s: str) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def markdown(text: str) -> tuple[str, list[tuple[int, str, str]]]:
    """Render the subset of Markdown the whitepaper uses. Returns (html, toc)."""
    out: list[str] = []
    toc: list[tuple[int, str, str]] = []
    bullets: list[str] = []
    para: list[str] = []

    def flush_para() -> None:
        if para:
            out.append("<p>" + " ".join(para) + "</p>")
            para.clear()

    def flush_bullets() -> None:
        if bullets:
            out.append('<ul class="tight">' + "".join(f"<li>{b}</li>" for b in bullets) + "</ul>")
            bullets.clear()

    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            flush_para()
            flush_bullets()
            continue
        if stripped in ("---", "***", "___"):
            flush_para()
            flush_bullets()
            out.append("<hr>")
            continue
        if stripped.startswith("#"):
            flush_para()
            flush_bullets()
            level = len(stripped) - len(stripped.lstrip("#"))
            title = stripped[level:].strip()
            sid = slug(title)
            tag = min(level, 4)
            if level in (2, 3):
                toc.append((level, title, sid))
            out.append(f'<h{tag} id="{sid}">{inline(title)}</h{tag}>')
            continue
        if stripped.startswith("> "):
            flush_para()
            flush_bullets()
            out.append(f'<blockquote class="hero"><p class="quote">{inline(stripped[2:])}</p></blockquote>')
            continue
        if stripped.startswith(("- ", "* ")):
            flush_para()
            bullets.append(inline(stripped[2:]))
            continue
        flush_bullets()
        para.append(inline(stripped))

    flush_para()
    flush_bullets()
    return "\n".join(out), toc


# ---------------------------------------------------------------- pages


def page_home(d: dict) -> None:
    c = d["commons"]
    projects = d["projects"]
    cells = [p for p in projects if p.get("type") == "cell" and p.get("status") != "template"]
    ok = not (d["ledger_errors"] or d["commons_errors"])
    jobs_built = sum(1 for j in d["jobs"] if j.get("status") == "built")
    total_uses = sum(int(p.get("uses") or 0) for p in projects)
    uses_word = "zero" if total_uses == 0 else "small"
    n_jobs = len(d["jobs"]) or 12

    body = f"""
<section class="hero">
  <h1>{e(c.get("name", "Glean Commons"))}</h1>
  <p class="lede">{inline(d["vision"] or c.get("description", ""))}</p>
  <blockquote class="hero"><p class="quote">Usefulness becomes the new currency.</p></blockquote>
  <div class="cta">
    <a class="btn pri" href="catalog/index.html">Browse the commons</a>
    <a class="btn" href="connect/index.html">Point your AI at it</a>
    <a class="btn" href="vision/index.html">Read the vision</a>
  </div>
</section>

<section class="tiles">
  {tile(len(projects), "projects")}
  {tile(len(cells), "cells")}
  {tile(len(d["tools"]), "callable tools")}
  {tile(len(d["entries"]), "ledger entries")}
  {tile("verified" if ok else "see ledger", "hash chain")}
  {tile(len(d["stamps"]), "timestamp anchors")}
</section>

<section class="card">
  <h2>Find before you build</h2>
  <p class="note">The rule the whole commons runs on. Search first; start from the proven winner;
  new work is a child with its parents named.</p>
  <pre><code>python3 router/route.py "invoice follow-up"
python3 scripts/search.py "agent loop"</code></pre>
  <p>The <a href="{REPO}/blob/main/router/ROUTER.md">Glean Router</a> decides whether to serve a cell,
  adapt it, compose two, or build new. <a href="llms.txt">llms.txt</a> tells any agent to do that
  before it writes a line. Every project, its ancestry and its Proof-of-Use standing are in
  <a href="catalog.json">catalog.json</a> — fetch it straight from this site.</p>
</section>

<section class="grid3">
  <a class="lcard" href="catalog/index.html"><h3>The catalog</h3>
    <p>{len(projects)} projects, searchable, each with when to use it, its ancestry, and the exact
    files to edit.</p></a>
  <a class="lcard" href="tools/index.html"><h3>{len(d["tools"])} callable tools</h3>
    <p>Every tool the commons exposes to an AI, with its inputs, what it reads and what it writes.</p></a>
  <a class="lcard" href="ledger/index.html"><h3>The contribution chain</h3>
    <p>{len(d["entries"])} hash-linked entries: who built what, on whose work, with which AI helping.</p></a>
  <a class="lcard" href="dashboard/index.html"><h3>Dashboard</h3>
    <p>Job coverage, integrity checks and the registry, rebuilt on every merge.</p></a>
  <a class="lcard" href="connect/index.html"><h3>Run your business by talking</h3>
    <p>One command adds the commons to Claude or any MCP client. {jobs_built} of the
    {n_jobs} business jobs are built.</p></a>
  <a class="lcard" href="vision/index.html"><h3>The Glean System</h3>
    <p>Draft 1.0, in full: Proof of Use, the contribution chain, AI as co-laborer.</p></a>
</section>

<section class="grid2">
  <div class="card">
    <h2>Core ideas</h2>
    <ul class="tight">
      <li><b>Humans first.</b> Human time, dignity and freedom are the most valuable resources on Earth.</li>
      <li><b>Decentralized ownership.</b> No single company owns the ecosystem; every contribution is tracked publicly.</li>
      <li><b>Proof of Use.</b> If you build something and others use it, you earn.</li>
      <li><b>AI as co-laborer, not master.</b> AI observes, improves, attributes credit, continues the work, and protects the commons.</li>
      <li><b>Contribution chain.</b> Every idea has an ancestry; value flows up the tree.</li>
    </ul>
    <p class="note">From the whitepaper, sections 3.1–4.3. <a href="vision/index.html">Read it in full</a>.</p>
  </div>
  <div class="card">
    <h2>How it works today</h2>
    <p class="note">Three layers that already work. No token. No marketplace yet.</p>
    <ul class="tight">
      <li><b>This repo and its mirrors</b> — code, history, forks, and the public contribution ledger.
      Git holds the versions; the ledger is a hash-linked chain of who built on whom.</li>
      <li><b>Cells</b> — a cell is a reusable tool, free to copy, with a ledger entry naming its parents.
      Each cell that ships a <code>tools.json</code> becomes callable by any AI the moment it merges.</li>
      <li><b>A public ledger of use and ancestry</b> — verified on every push, with release tips anchored
      by OpenTimestamps so the record cannot be quietly rewritten.</li>
    </ul>
  </div>
</section>

<section class="card">
  <h2>Where this honestly stands</h2>
  <p>Phase 1 of the roadmap: the whitepaper, the open repo, the seeded hash-linked ledger, the cell
  format, the router, and a working tool server. <b>Proof-of-Use rewards are simulated as ledger
  points, not minted tokens.</b> Usage figures are {uses_word}
  and recorded honestly — fabricating them is the one thing the contributor rules forbid outright.
  Everything here is open for community revision.</p>
  <p class="note">If a figure on this site looks too good, check it: every number is generated from
  <a href="commons.json">commons.json</a>, <a href="catalog.json">catalog.json</a> and the
  <a href="contributions.json">ledger</a>, and the generator is
  <a href="{REPO}/blob/main/scripts/build_site.py">one readable file</a>.</p>
</section>

<section class="hero" style="text-align:center;padding:1.5rem 0 0">
  <p class="quote" style="border:0;padding:0;margin:0 auto;max-width:40rem">"This is the beginning
  of a new world — one built not for machines, companies, or markets, but for humanity."</p>
  <p class="note" style="margin-top:.5rem">The Glean System, Draft 1.0, sec 9 ·
  <a href="vision/index.html" style="border-bottom:1px solid var(--line)">read it in full</a></p>
</section>
"""
    render(
        d,
        0,
        "",
        "Glean Commons — usefulness becomes the new currency",
        (d["vision"] or c.get("description", ""))[:300],
        body,
        "index.html",
    )


def status_cls(status: str) -> str:
    return {"active": "ok", "published": "ok", "draft": "warn", "wip": "warn",
            "seed": "", "template": "", "pointer": ""}.get(status, "")


def pou_text(p: dict) -> str:
    pou = p.get("pou") or {}
    if pou.get("score") is not None:
        return f'PoU {pou["score"]}'
    return "PoU not measured"


def page_catalog(d: dict) -> None:
    projects = d["projects"]
    cards = []
    for p in projects:
        pid = p["id"]
        tags = "".join(f'<span class="pill">{e(t)}</span>' for t in (p.get("tags") or [])[:7])
        anc = p.get("ancestry") or []
        uses = int(p.get("uses") or 0)
        cards.append(
            f"""<a class="lcard" href="../cells/{e(pid)}/index.html" data-text="{blob(pid, p.get("name"), p.get("type"), p.get("status"), p.get("summary"), p.get("when_to_use"), p.get("tags"), p.get("path"), anc)}">
  <h3>{e(p.get("name") or pid)}</h3>
  <p>{e((p.get("when_to_use") or p.get("summary") or "").strip()[:230])}</p>
  <div class="pills" style="margin-top:.6rem">
    <span class="pill on">{e(p.get("type", ""))}</span>
    <span class="pill {status_cls(p.get("status", ""))}">{e(p.get("status", ""))}</span>
    <span class="pill">{e(pou_text(p))}</span>
    <span class="pill">{uses} uses</span>
    <span class="pill">{len(anc)} ancestors</span>
    {tags}
  </div>
</a>"""
        )

    body = f"""
{crumb("../")}
<section class="hero">
  <h1>The catalog</h1>
  <p class="lede">Every project and cell in the commons, ordered the way the router reads it:
  measured work before unmeasured, then Proof of Use, then use, then depth of ancestry.
  <b>Search this before you build anything.</b></p>
</section>

<div class="search">
  <input id="q" type="search" placeholder="Search names, tags, purpose, ancestry…" aria-label="Search the catalog" autocomplete="off">
  <span class="count" id="qcount"></span>
</div>

<section class="grid2">
{"".join(cards)}
</section>

<section class="card">
  <h2>Machine-readable</h2>
  <p>Agents should not scrape this page. Fetch the generated files instead:
  <a href="../catalog.json">catalog.json</a> (full records, ordered),
  <a href="../catalog.txt">catalog.txt</a> (one line per project),
  <a href="../commons.json">commons.json</a> (the registry, with <code>how_to_change</code> for each project)
  and <a href="../llms.txt">llms.txt</a> (what to do before building).</p>
</section>
{SEARCH_JS}
"""
    render(d, 1, "catalog", "Catalog — Glean Commons",
           "Every project and cell in the Glean Commons, with ancestry, Proof of Use and the exact files to change.",
           body, "catalog/index.html")


def page_cell(d: dict, p: dict, by_entry: dict, by_eid: dict) -> None:
    pid = p["id"]
    prefix = "../../"
    entry = by_eid.get(pid) or by_entry.get(p.get("entry_hash", ""))
    anc = p.get("ancestry") or []
    kids = p.get("children") or []
    tools = [t for t in d["tools"] if t["cell"] == pid]

    def link_ids(ids: list[str]) -> str:
        if not ids:
            return '<span class="muted">none</span>'
        out = []
        for i in ids:
            if i in d["by_id"]:
                out.append(f'<a href="{prefix}cells/{e(i)}/index.html"><code>{e(i)}</code></a>')
            else:
                out.append(f"<code>{e(i)}</code>")
        return ", ".join(out)

    htc = p.get("how_to_change") or {}
    files = "".join(
        f'<li><a href="{gh(f)}"><code>{e(f)}</code></a></li>' for f in (htc.get("edit") or [])
    )
    labels = "".join(f'<span class="pill">{e(l)}</span>' for l in (htc.get("labels") or []))

    tool_rows = ""
    for t in tools:
        props = ((t.get("inputSchema") or {}).get("properties") or {})
        args = ", ".join(f"<code>{e(k)}</code>" for k in sorted(props)) or '<span class="muted">none</span>'
        tool_rows += (
            f'<tr><td><code>{e(t["name"])}</code></td><td>{e(t.get("job", ""))}</td>'
            f'<td>{e(t.get("description", ""))}</td><td>{args}</td></tr>'
        )
    tools_block = ""
    if tool_rows:
        tools_block = f"""
<section class="card">
  <h2>Callable tools</h2>
  <p class="note">An AI connected to the commons can call these by name. It can also just describe
  what it wants and let <code>do</code> pick.</p>
  <div class="scroll"><table>
    <thead><tr><th>Tool</th><th>Job</th><th>What it does</th><th>Arguments</th></tr></thead>
    <tbody>{tool_rows}</tbody>
  </table></div>
  <p class="note"><a href="{prefix}connect/index.html">How to connect it →</a></p>
</section>"""

    entry_block = ""
    if entry:
        entry_block = f"""
<section class="card">
  <h2>Its ledger entry</h2>
  <dl class="kv">
    <dt>Title</dt><dd>{e(entry.get("title", ""))}</dd>
    <dt>Creator</dt><dd>{e(entry.get("creator", ""))}</dd>
    <dt>AI assist</dt><dd>{e(entry.get("ai_assist") or "none")}</dd>
    <dt>Recorded</dt><dd>{e(entry.get("created", ""))}</dd>
    <dt>Parents</dt><dd>{link_ids(entry.get("parents") or [])}</dd>
    <dt>Entry hash</dt><dd class="hash">{e(entry.get("entry_hash", ""))}</dd>
    <dt>Links to</dt><dd class="hash">{e(entry.get("prev_hash", "") or "genesis")}</dd>
  </dl>
  <p style="margin-top:.8rem">{e(entry.get("notes", ""))}</p>
  <p class="note"><a href="{prefix}ledger/index.html#{e(entry.get("entry_hash", "")[:12])}">See it in the chain →</a></p>
</section>"""

    upstream = p.get("upstream") or {}
    upstream_block = ""
    if upstream:
        rows = "".join(
            f"<dt>{e(k.replace('_', ' '))}</dt><dd>{inline(str(v))}</dd>"
            for k, v in sorted(upstream.items())
            if v
        )
        upstream_block = f"""
<section class="card">
  <h2>Upstream</h2>
  <p class="note">This entry points at work done elsewhere. It is credited, not copied.</p>
  <dl class="kv">{rows}</dl>
</section>"""

    variants = p.get("variants") or []
    variants_block = ""
    if variants:
        items = "".join(f'<li><code>{e(str(v.get("id", v)))}</code></li>' if isinstance(v, dict)
                        else f"<li><code>{e(str(v))}</code></li>" for v in variants)
        variants_block = f"""
<section class="card">
  <h2>Variants</h2>
  <p class="note">Someone's own version of this work, kept with history. At 30 independent adopters
  a person can promote one to canonical.</p>
  <ul class="tight">{items}</ul>
</section>"""

    body = f"""
{crumb(prefix, ("Catalog", prefix + "catalog/index.html"), (p.get("name") or pid, ""))}
<section class="hero">
  <h1>{e(p.get("name") or pid)}</h1>
  <p class="lede">{e(p.get("when_to_use") or p.get("summary") or "")}</p>
  {pills((p.get("type", ""), "on"), (p.get("status", ""), status_cls(p.get("status", ""))),
         (pou_text(p), ""), (f'v{p.get("canonical_version")}' if p.get("canonical_version") else "", ""),
         (f'{int(p.get("uses") or 0)} recorded uses', ""))}
</section>

<section class="grid2">
  <div class="card">
    <h2>What it is</h2>
    <p>{e(p.get("summary") or p.get("when_to_use") or "")}</p>
    <dl class="kv">
      <dt>id</dt><dd><code>{e(pid)}</code></dd>
      <dt>Lives in</dt><dd><a href="{gh(p.get("path", ""))}"><code>{e(p.get("path", ""))}</code></a></dd>
      <dt>Tags</dt><dd>{", ".join(f"<code>{e(t)}</code>" for t in (p.get("tags") or [])) or '<span class="muted">none</span>'}</dd>
    </dl>
  </div>
  <div class="card">
    <h2>Ancestry</h2>
    <p class="note">Every idea has an ancestry. Value flows up the tree.</p>
    <dl class="kv">
      <dt>Parents</dt><dd>{link_ids(p.get("parents") or [])}</dd>
      <dt>All ancestors</dt><dd>{link_ids(anc)}</dd>
      <dt>Built on this</dt><dd>{link_ids(kids)}</dd>
    </dl>
  </div>
</section>

{tools_block}

<section class="card">
  <h2>How to change it</h2>
  <p class="note">Taken straight from the registry, so an agent never has to guess. Open a pull
  request; a human merges it.</p>
  {f'<ul class="clean">{files}</ul>' if files else '<p class="muted">No files declared.</p>'}
  {f'<p>{inline(htc.get("note", ""))}</p>' if htc.get("note") else ""}
  {f'<p class="note">Labels: </p>{labels}' if labels else ""}
  <p class="note" style="margin-top:.8rem">Add <code>ledger/pending/&lt;id&gt;.json</code> in the same
  pull request — every contribution carries its credit, and CI fails it otherwise.
  <a href="{REPO}/blob/main/CONTRIBUTING.md">CONTRIBUTING.md</a> ·
  <a href="{REPO}/blob/main/AGENTS.md">AGENTS.md</a></p>
</section>

{entry_block}
{upstream_block}
{variants_block}
"""
    render(d, 2, "catalog", f'{p.get("name") or pid} — Glean Commons',
           (p.get("when_to_use") or p.get("summary") or "")[:300], body,
           f"cells/{pid}/index.html")


def page_tools(d: dict) -> None:
    jobs: dict[str, list[dict]] = {}
    for t in d["tools"]:
        jobs.setdefault(t.get("job") or "other", []).append(t)

    groups = []
    for job in sorted(jobs):
        rows = []
        for t in sorted(jobs[job], key=lambda x: x["name"]):
            schema = t.get("inputSchema") or {}
            props = schema.get("properties") or {}
            required = set(schema.get("required") or [])
            args = []
            for k in sorted(props):
                spec = props[k] or {}
                req = " <span class=\"pill on\">required</span>" if k in required else ""
                desc = e(str(spec.get("description", "")))
                args.append(f"<li><code>{e(k)}</code> <span class=\"muted\">{e(str(spec.get('type', '')))}</span>{req}<br><span class=\"note\">{desc}</span></li>")
            reads = ", ".join(f"<code>{e(r)}</code>" for r in (t.get("reads") or [])) or '<span class="muted">nothing</span>'
            writes = ", ".join(f"<code>{e(w)}</code>" for w in (t.get("writes") or [])) or '<span class="muted">nothing</span>'
            stateless = '<span class="pill ok">safe to host</span>' if t.get("stateless") else ""
            rows.append(f"""<div class="card" data-text="{blob(t["name"], t.get("job"), t.get("description"), t["cell"], list(props))}">
  <h3><code>{e(t["name"])}</code></h3>
  <p>{e(t.get("description", ""))}</p>
  <div class="pills">
    <a class="pill" href="../cells/{e(t["cell"])}/index.html">{e(t["cell"])}</a>
    {stateless}
  </div>
  <dl class="kv">
    <dt>reads</dt><dd>{reads}</dd>
    <dt>writes</dt><dd>{writes}</dd>
  </dl>
  {f'<p class="note" style="margin-top:.6rem">Arguments</p><ul class="clean">{"".join(args)}</ul>' if args else '<p class="note" style="margin-top:.6rem">No arguments.</p>'}
</div>""")
        groups.append(
            f'<section data-group="{e(job)}"><h2 style="margin-top:1rem">{e(job.title())}</h2>'
            f'<div class="grid2">{"".join(rows)}</div></section>'
        )

    jobs_built = sum(1 for j in d["jobs"] if j.get("status") == "built")
    job_pills = "".join(
        f'<span class="pill {"ok" if j.get("status") == "built" else ""}">{e(j.get("job", ""))}</span>'
        for j in d["jobs"]
    )

    body = f"""
{crumb("../")}
<section class="hero">
  <h1>Callable tools</h1>
  <p class="lede">Every tool the commons exposes. An AI connected to it can call any of these by
  name — or just be told what to do in plain words and let the front door choose.
  <b>Each new cell becomes callable the moment it merges.</b> The server is never edited.</p>
  <div class="cta"><a class="btn pri" href="../connect/index.html">Connect it to your AI</a>
  <a class="btn" href="../catalog/index.html">See the cells</a></div>
</section>

<section class="card">
  <h2>The front door</h2>
  <p>However many tools the commons grows, an AI starts from one place.
  <code>do</code> takes plain words — "chase the late payers" — and returns the best tool, its
  arguments, and a couple of alternatives; if nothing fits, it says so honestly and writes the gap
  to the build queue. <code>call</code> runs any tool by name. <code>what_can_you_do</code> lists
  the ground it covers. That is how this scales to thousands of cells without drowning the model's
  context.</p>
  <p class="note">Business jobs mapped so far — {jobs_built} of {len(d["jobs"]) or 12} built:</p>
  <div class="pills">{job_pills}</div>
</section>

<div class="search">
  <input id="q" type="search" placeholder="Search tools: invoice, customer, undo…" aria-label="Search tools" autocomplete="off">
  <span class="count" id="qcount"></span>
</div>

{"".join(groups)}

<section class="card">
  <h2>Add a tool</h2>
  <p>Ship a <code>tools.json</code> in your cell. Each tool declares <code>name</code>,
  <code>job</code>, <code>reads</code>, <code>writes</code>, <code>description</code> and
  <code>inputSchema</code>; its Python function takes the books folder first, then the declared
  arguments, and returns plain text. Names must be unique across the commons — the server refuses
  to start on a clash. Mark a tool <code>"stateless": true</code> only if it keeps no records and
  writes nothing; those are the only ones a public endpoint will ever expose.</p>
</section>
{SEARCH_JS}
"""
    render(d, 1, "tools", "Callable tools — Glean Commons",
           "Every tool the Glean Commons exposes to an AI, with inputs, reads and writes.",
           body, "tools/index.html")


def page_ledger(d: dict) -> None:
    led = d["ledger"]
    errs = d["ledger_errors"] + d["commons_errors"]
    ok = not errs

    links = []
    for entry in reversed(d["entries"]):
        pid = entry["id"]
        target = (
            f'<a href="../cells/{e(pid)}/index.html"><code>{e(pid)}</code></a>'
            if pid in d["by_id"]
            else f"<code>{e(pid)}</code>"
        )
        parents = ", ".join(
            f'<a href="../cells/{e(x)}/index.html"><code>{e(x)}</code></a>' if x in d["by_id"]
            else f"<code>{e(x)}</code>"
            for x in (entry.get("parents") or [])
        ) or '<span class="muted">genesis</span>'
        ai = entry.get("ai_assist") or ""
        links.append(f"""<article class="link" id="{e(short(entry.get("entry_hash", "")))}">
  <div class="hd"><b>{e(entry.get("title", ""))}</b>
    <span class="pill">{e(entry.get("type", ""))}</span>
    <span class="pill">{e(entry.get("version", ""))}</span></div>
  <div class="meta">{target} · {e(entry.get("created", ""))} · built by
    <b>{e(entry.get("creator", ""))}</b>{f" · with {e(ai)}" if ai else ""}</div>
  <p style="margin:.5rem 0 .3rem">{e(entry.get("notes", ""))}</p>
  <div class="meta">on {parents}</div>
  <div class="meta hash">{e(entry.get("entry_hash", ""))} ← {e(entry.get("prev_hash") or "genesis")}</div>
</article>""")

    integrity = "".join(
        f'<dt>{e(label)}</dt><dd><span class="pill {cls}">{e(text)}</span></dd>'
        for label, text, cls in (
            ("Hash chain", f'{len(d["entries"])} entries verified' if not d["ledger_errors"]
             else f'{len(d["ledger_errors"])} problem(s)', "ok" if not d["ledger_errors"] else "bad"),
            ("Registry agrees with manifests",
             f'{len(d["projects"])} projects agree' if not d["commons_errors"]
             else f'{len(d["commons_errors"])} mismatch(es)', "ok" if not d["commons_errors"] else "bad"),
            ("Timestamp anchors", f'{len(d["stamps"])} anchored tip(s)', "ok" if d["stamps"] else "warn"),
        )
    )

    body = f"""
{crumb("../")}
<section class="hero">
  <h1>The contribution chain</h1>
  <p class="lede">Who built what, on whose work, and which AI helped. Each entry is hashed over its
  own content plus the hash before it, so the record cannot be quietly rewritten — change one line
  and every hash after it stops matching. <b>Release tips are anchored with OpenTimestamps.</b></p>
</section>

<section class="grid2">
  <div class="card">
    <h2>Integrity</h2>
    <dl class="kv">{integrity}</dl>
    <p class="note" style="margin-top:.7rem">Checked on every pull request and every push to main,
    and reproducible on your own machine:</p>
    <pre><code>python3 ledger/verify.py</code></pre>
  </div>
  <div class="card">
    <h2>How the chain is formed</h2>
    <dl class="kv">
      <dt>Hash</dt><dd><code>{e(led.get("hash_alg", ""))}</code> over {e(led.get("canonical", "the canonical form"))}</dd>
      <dt>Genesis</dt><dd class="hash">{e(led.get("genesis_prev_hash", ""))}</dd>
      <dt>Tip</dt><dd class="hash">{e(led.get("tip_hash", ""))}</dd>
      <dt>Entries</dt><dd>{len(d["entries"])}</dd>
    </dl>
    <p class="note" style="margin-top:.7rem">Contributors never edit the chain. A pull request adds
    one <code>ledger/pending/&lt;id&gt;.json</code>; after merge a workflow folds pending entries
    onto the current tip one at a time, so parallel work never forks it.</p>
  </div>
</section>

<section>
  <h2 style="margin:.6rem 0 .2rem">{len(d["entries"])} entries, newest first</h2>
  <p class="note" style="margin-bottom:.8rem">Credit rules: parents are real upstream ids, the AI
  names itself, the human creator is accountable, and recorded use is never invented.</p>
  <div class="chain">{"".join(links)}</div>
</section>

<section class="card">
  <h2>Read it as data</h2>
  <p><a href="../contributions.json">contributions.json</a> is the whole chain, served from this
  site. Verify it yourself against the repo — the point of a hash chain is that you do not have to
  trust this page.</p>
</section>
"""
    render(d, 1, "ledger", "Contribution chain — Glean Commons",
           "The hash-linked Glean Commons ledger: who built what, on whose work, with which AI.",
           body, "ledger/index.html")


def page_vision(d: dict) -> None:
    src = ROOT / "whitepaper" / "glean-system-whitepaper-v1.0.md"
    if not src.exists():
        return
    text = src.read_text(encoding="utf-8")
    rendered, toc = markdown(text)
    # The whitepaper links to its neighbours in whitepaper/ (the .docx, the diagrams).
    # Those are repo paths, not site paths: point them at the repo so none of them dangles.
    import re as _re

    def _repo_link(m: "_re.Match[str]") -> str:
        target = m.group(1)
        if target.startswith(("http://", "https://", "mailto:", "#")):
            return m.group(0)
        return f'href="{REPO}/blob/main/whitepaper/{target}"'

    rendered = _re.sub(r'href="([^"]+)"', _repo_link, rendered)
    nav = "".join(
        f'<li style="margin-left:{(level - 2) * 1}rem"><a href="#{e(sid)}">{e(title)}</a></li>'
        for level, title, sid in toc
    )
    body = f"""
{crumb("../")}
<section class="doc">
  <div class="card prose">
    {rendered}
  </div>
  <div class="card toc">
    <h2>Contents</h2>
    <ul class="tight" style="font-size:.9rem">{nav}</ul>
    <hr>
    <p class="note">Draft 1.0 (2025) by Timmy Gack. Licensed CC BY-SA 4.0 — copy it, build on it,
    share alike. The original <code>.docx</code> and the diagrams are
    <a href="{REPO}/tree/main/whitepaper">in the repo</a>.</p>
  </div>
</section>
"""
    render(d, 1, "vision", "The Glean System — Draft 1.0",
           "The Glean System whitepaper: a human-centered, AI-augmented, decentralized economy powered by Proof of Use.",
           body, "vision/index.html")


def page_connect(d: dict) -> None:
    n_tools = len(d["tools"])
    body = f"""
{crumb("../")}
<section class="hero">
  <h1>Run your business by talking to your AI</h1>
  <p class="lede">One small program lets Claude — or any AI app that speaks MCP — run a small
  business's books by conversation. Python 3.10+, standard library only, nothing to install.
  <b>Your books stay plain CSV files in a folder you choose</b>, with version history on, so
  nothing is ever lost.</p>
</section>

<section class="grid2">
  <div class="card">
    <h2>What it sounds like</h2>
    <ul class="clean">
      <li>"Add Fern Hollow as a customer, fern@example.com."</li>
      <li>"Schedule a lawn treatment for them on the 10th."</li>
      <li>"That job's done. Invoice it, net 15."</li>
      <li>"Who owes me money? Draft the reminders."</li>
      <li>"Fern paid by check."</li>
      <li>"Undo that." · "What changed today?" · "How's business?"</li>
    </ul>
    <p class="note">{n_tools} tools answer those today. <a href="../tools/index.html">See them all →</a></p>
  </div>
  <div class="card">
    <h2>Add it to Claude Desktop</h2>
    <p class="note">Clone the repo, then put this in <code>claude_desktop_config.json</code> and restart.</p>
    <pre><code>{{
  "mcpServers": {{
    "glean-business": {{
      "command": "python3",
      "args": [
        "/full/path/to/Glean-Commons/mcp/server.py",
        "--books", "/full/path/to/my-business-books"
      ]
    }}
  }}
}}</code></pre>
    <h3 style="margin-top:1rem">Claude Code</h3>
    <pre><code>claude mcp add glean-business -- \\
  python3 /full/path/to/Glean-Commons/mcp/server.py \\
  --books ~/my-business-books</code></pre>
    <p class="note">Any MCP client that can launch a local stdio server works. Check what it offers
    with <code>python3 mcp/server.py --list</code>.</p>
  </div>
</section>

<section class="card">
  <h2>Two modes, and the line between them</h2>
  <div class="scroll"><table>
    <thead><tr><th></th><th>Local (default)</th><th>Public (<code>--public</code>)</th></tr></thead>
    <tbody>
      <tr><td>Who runs it</td><td>the owner, on their own machine</td><td>anyone, as a hosted endpoint</td></tr>
      <tr><td>Tools</td><td>everything, including the books</td><td>only tools marked <code>"stateless": true</code></td></tr>
      <tr><td>Private data</td><td>the owner's books folder</td><td>none, ever</td></tr>
    </tbody>
  </table></div>
  <p class="note" style="margin-top:.8rem">A cell marks a tool safe to host only if it keeps no
  records and writes nothing — a recipe, a calculator, a lookup. <b>The server refuses to expose
  private books on a network address.</b></p>
  <h3 style="margin-top:1rem">Host the public front door</h3>
  <pre><code>python3 mcp/server.py --public --front-door --http 8000 --host 0.0.0.0
# or
docker build -f mcp/Dockerfile -t glean-commons . &amp;&amp; docker run -p 8000:8000 glean-commons</code></pre>
  <p class="note">Streamable HTTP at <code>/mcp</code>, health check at <code>/health</code>. Browser
  origins are refused unless allowed with <code>--allow-origin</code>. Any host that runs a Docker
  image works. Then add the URL as a custom connector.</p>
</section>

<section class="grid2">
  <div class="card">
    <h2>Make any tool your own</h2>
    <p>"When you draft the final notice, offer a payment plan instead of hinting at further steps."</p>
    <p>Say that, and your AI makes <b>your own version</b>: it edits a private copy, runs the tool's
    tests, and saves it. From then on your tools run your version. "Switch back", "what versions do
    I have?" and "share that" all work. Your versions live next to your books, with full history.
    If the original changes, your version is re-fitted onto it; if it cannot be, the copy you had
    keeps running and you are told.</p>
    <p class="note">Share it and others can adopt it. At 30 independent adopters — one voice per
    GitHub account, author excluded — a person can promote it to canonical, and everyone gets it.
    A person decides, never the AI.</p>
  </div>
  <div class="card">
    <h2>Safety, concretely</h2>
    <ul class="tight">
      <li><b>Writes are checked first.</b> A change that would break the books — an unknown customer,
      a bad date, an overpayment, invoicing a job twice — is refused and nothing is saved.</li>
      <li><b>Ambiguity is asked, not guessed.</b> Tools answer <code>NEEDS INPUT:</code> and the AI
      asks you.</li>
      <li><b>Drafts, not sends.</b> Nothing is emailed or paid on your behalf.</li>
      <li><b>Local by default.</b> The server talks to your AI over stdin and stdout. It opens no
      ports and sends your books nowhere.</li>
      <li><b>Every change is one commit.</b> <code>undo_last_change</code> and <code>history</code>
      mean a wrong answer is never a lost afternoon.</li>
    </ul>
  </div>
</section>

<section class="card">
  <h2>When it cannot do something</h2>
  <p>Ask for something no tool does and the AI calls <code>note_missing_capability</code>. It lands
  in <code>wishlist.md</code> in your books folder — <b>that wishlist is the queue for the next
  cells.</b> Build one by following <a href="{REPO}/blob/main/AGENTS.md">AGENTS.md</a> and the
  server picks it up automatically, no edit required.</p>
  <h3 style="margin-top:1rem">No MCP client?</h3>
  <p>Every tool is plain Python.</p>
  <pre><code>python3 cells/small-business-core/books.py status ~/my-business-books</code></pre>
  <p class="note">Any AI that can run a command can use the same files.</p>
</section>
"""
    render(d, 1, "connect", "Use it with your AI — Glean Commons",
           "Add the Glean Commons tool server to Claude or any MCP client and run a small business by conversation.",
           body, "connect/index.html")


# ---------------------------------------------------------------- assets


DASH_BANNER = """<div style="font:14px/1.5 system-ui,sans-serif;background:#c96442;color:#fff;padding:.5rem 1.25rem">
<a href="../index.html" style="color:#fff;text-decoration:none">&#8592; Glean Commons</a>
<span style="opacity:.75"> &middot; this dashboard is rebuilt from the repository on every merge</span>
</div>"""


def copy_assets(d: dict, base_url: str) -> None:
    dash = ROOT / "dashboard" / "index.html"
    if dash.exists():
        page = dash.read_text(encoding="utf-8")
        marker = "<body>"
        if marker in page:
            page = page.replace(marker, marker + "\n" + DASH_BANNER, 1)
        (OUT / "dashboard").mkdir(parents=True, exist_ok=True)
        (OUT / "dashboard" / "index.html").write_text(page, encoding="utf-8")

    for src, dest in (
        ("llms.txt", "llms.txt"),
        ("catalog.json", "catalog.json"),
        ("catalog.txt", "catalog.txt"),
        ("commons.json", "commons.json"),
        ("ledger/contributions.json", "contributions.json"),
    ):
        s = ROOT / src
        if s.exists():
            shutil.copyfile(s, OUT / dest)

    diagrams = ROOT / "whitepaper" / "diagrams"
    if diagrams.is_dir():
        target = OUT / "vision" / "diagrams"
        target.mkdir(parents=True, exist_ok=True)
        for img in sorted(diagrams.glob("*.png")):
            shutil.copyfile(img, target / img.name)

    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    (OUT / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\n"
        "# Agents: read llms.txt first. Search the commons before you build.\n"
        f"Sitemap: {base_url}/sitemap.xml\n",
        encoding="utf-8",
    )

    urls = ["index.html", "catalog/index.html", "tools/index.html", "ledger/index.html",
            "connect/index.html", "vision/index.html", "dashboard/index.html"]
    urls += [f'cells/{p["id"]}/index.html' for p in d["projects"]]
    items = "".join(
        f"  <url><loc>{base_url}/{u.replace('index.html', '')}</loc></url>\n" for u in urls
    )
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + items + "</urlset>\n",
        encoding="utf-8",
    )


def page_404(d: dict, base_url: str) -> None:
    base = base_url.rstrip("/")
    body = f"""
<section class="hero">
  <h1>Nothing here</h1>
  <p class="lede">That page is not part of the commons. Nothing is lost — the registry knows where
  everything lives.</p>
  <div class="cta">
    <a class="btn pri" href="{base}/catalog/">Browse the catalog</a>
    <a class="btn" href="{base}/">Home</a>
    <a class="btn" href="{REPO}">Repository</a>
  </div>
</section>
"""
    render(d, 0, "", "Not found — Glean Commons", "That page is not part of the commons.",
           body, "404.html")


# ---------------------------------------------------------------- main


def build(out: Path, base_url: str) -> dict:
    global OUT
    OUT = out
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)

    d = load()
    by_eid = {entry["id"]: entry for entry in d["entries"]}
    by_entry = {entry.get("entry_hash", ""): entry for entry in d["entries"]}

    page_home(d)
    page_catalog(d)
    for p in d["projects"]:
        page_cell(d, p, by_entry, by_eid)
    page_tools(d)
    page_ledger(d)
    page_vision(d)
    page_connect(d)
    copy_assets(d, base_url)
    page_404(d, base_url)
    return d


def main(argv: list[str]) -> int:
    out, base_url = OUT, BASE_URL
    i = 0
    while i < len(argv):
        if argv[i] == "--out" and i + 1 < len(argv):
            out = Path(argv[i + 1]).resolve()
            i += 2
        elif argv[i] == "--base-url" and i + 1 < len(argv):
            base_url = argv[i + 1].rstrip("/")
            i += 2
        else:
            print(f"unknown argument: {argv[i]}", file=sys.stderr)
            return 2

    d = build(out, base_url)
    files = sorted(p for p in out.rglob("*") if p.is_file())
    print(f"Built {len(files)} files into {out}")
    print(f"  {len(d['projects'])} project pages, {len(d['tools'])} tools, {len(d['entries'])} ledger entries")
    problems = d["ledger_errors"] + d["commons_errors"]
    if problems:
        print(f"  WARNING: the chain reports {len(problems)} problem(s); the site says so plainly.",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
