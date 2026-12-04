# The public site

The commons, as a public address a person or an agent can open.

`python3 scripts/build_site.py` reads the repo and writes a static site to `site/public/`:

| Page | What it is |
|------|------------|
| `index.html` | What the commons is, with live counts taken from the registry and the chain |
| `catalog/` | Every project, searchable, ordered the way the router reads it |
| `cells/<id>/` | One page per project: ancestry, tools, ledger entry, and the exact files to change |
| `tools/` | Every callable tool across the commons, with inputs, reads and writes |
| `ledger/` | The hash-linked contribution chain, with its integrity report |
| `vision/` | The whitepaper, Draft 1.0 |
| `connect/` | How to point Claude or any MCP client at the commons |
| `dashboard/` | The existing dashboard, with a way back |
| `llms.txt`, `catalog.json`, `catalog.txt`, `commons.json`, `contributions.json` | The generated files, served over HTTP so an agent can fetch them |

## Rules this page keeps

- **Generated, never hand-written.** Every figure comes from `commons.json`, `catalog.json`, the
  ledger, or `cells/*/tools.json`. If a number here is wrong, the repo is wrong.
- **Deterministic.** Same repo in, same bytes out: no wall-clock, no network. CI builds it twice and
  diffs the two trees.
- **Stdlib only**, like everything else in the commons.
- **Nothing third-party reaches the reader.** No external script, font, analytics or asset. Nobody is
  tracked for reading about a commons.
- **Honest about what is not built.** Unmeasured Proof of Use says so; zero uses says zero.

## Change it

Edit `scripts/build_site.py` (the generator) and `site/template.html` (the shell: head, CSS, nav,
footer). Never edit `site/public/` — it is generated and git-ignored.

```bash
python3 scripts/build_site.py                 # writes site/public/
python3 -m http.server -d site/public 8777    # then open http://127.0.0.1:8777/
```

Deployment is `.github/workflows/publish-site.yml`: on every push to `main` it rebuilds the catalog,
the dashboard and the site, verifies the chain, and deploys to GitHub Pages. A merged cell is on the
site as soon as the fold finishes. Nothing generated is committed.
