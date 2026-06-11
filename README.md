# Website Cloner — a Claude Code Skill

Turn any live URL into a **pixel-faithful, self-contained static copy** of a website — the kind you can screen-record for a video, hand off as a lead magnet, or study to learn a design.

It doesn't eyeball a screenshot and guess. It renders the page in a real headless browser, reads the **exact** computed values out of the DOM — colors, fonts, spacing, radii, shadows — grabs the screenshots, structure, fonts, and assets, then rebuilds the page section by section and QAs the result against the original.

---

## Install (with Claude Code)

Paste this to Claude Code:

> **Clone this git repo and put the `website-cloner` folder into my `~/.claude/skills/` folder so I can use the skill globally. Then run the one-time setup: `pip install playwright && python3 -m playwright install chromium`.**

That's it — the skill triggers automatically whenever you give Claude a URL and ask it to "clone this site", "rebuild this page", "turn this into a lead magnet", etc.

### Manual install

```bash
git clone https://github.com/andreasskyt/claude-website-cloner-skill.git
cp -R claude-website-cloner-skill/website-cloner ~/.claude/skills/website-cloner
pip install playwright && python3 -m playwright install chromium
```

---

## Requirements

- **Python 3.9+**
- **Playwright** (`pip install playwright`)
- **Chromium** for Playwright (`python3 -m playwright install chromium`)

Everything else the scripts use is in the Python standard library.

---

## How it works

1. **Capture** — `scripts/extract_site.py <url> <output_dir>` renders the page, waits for network idle, scrolls to trigger lazy content, then dumps:
   - `screenshot-desktop/tablet/mobile.png` — ground truth
   - `rendered.html` — the post-JS DOM
   - `design-tokens.json` — ranked colors, type scale, spacing, radii, shadows + real computed type samples
   - `structure.json` — ordered outline of sections/headings with y-position and height
   - `assets.json` + `assets/` — images, inline SVGs, fonts, favicon
   - `REPORT.md` — a one-screen summary
2. **Study** — read the report, screenshots, and tokens through five lenses: layout, typography, color, spacing/shape, imagery.
3. **Rebuild** — Claude builds a self-contained `clone/` (plain HTML + CSS by default) against CSS variables straight from the tokens, section by section.
4. **QA** — `scripts/screenshot.py <clone>/index.html out.png <width>` screenshots the clone so it can be diffed against the original, then fixed until they're hard to tell apart.

See `website-cloner/SKILL.md` for the full workflow and `website-cloner/references/rebuild-guide.md` for fidelity craft.

---

## Responsible use

Cloning is a legitimate design tool — rebuilding your own site, recreating a layout for a portfolio or sales demo, reverse-engineering to learn. But:

- **Don't pass someone else's brand off as your own**, and don't republish a competitor's live site as if it were yours. For a lead magnet, swap their logo/wordmark and brand copy for your own — clone the *design system and layout*, not their identity.
- Keep client-facing clones clearly framed as demonstrations.
- Don't try to capture content behind login walls or paywalls.

---

## License

MIT — see [LICENSE](LICENSE).
