---
name: website-cloner
description: Clone any live website into a pixel-faithful, self-contained static site from just its URL — for video demos, sales assets, and lead magnets. Reads the page in a real browser and extracts its screenshots, rendered DOM, design tokens (color, type, spacing, radius, shadow), structure, fonts, and assets, then rebuilds it section by section and QAs it against the original. Use this whenever the user gives a URL and wants to "copy this site", "clone this website", "rebuild this page", "recreate this landing page", "make a copy of this site to show in a video", "turn this into a lead magnet", "match this design exactly", or points at any site and says they want their own version of it. Trigger on a bare URL + any verb about copying/recreating/matching a website's look. This is the website-from-URL cloner; it is NOT for inventing a new design from scratch.
---

# Website Cloner

Turn a single URL into a faithful, self-contained static copy of a website — the kind you can screen-record for a video or hand over as a lead magnet. The job is **fidelity, not creativity**: the clone should make someone do a double-take. You are not designing; you are reverse-engineering a finished design and rebuilding it exactly.

This works because of one principle the amateur version gets wrong: **don't eyeball it from a screenshot and guess.** A real browser already computed every color, font, padding value, and shadow on that page. Read those exact values out of the DOM, pair them with the screenshot as ground truth, and the clone converges on the original instead of drifting into "AI slop that's vaguely similar."

## The five things a designer reads off a site to copy it

Everything the capture engine pulls maps to these five pillars. When you study the capture, study it through this lens — it's how a professional sees a page.

1. **Layout & structure** — the skeleton. Section order top-to-bottom, the grid, container max-width, where things align, header/hero/footer, and how it reflows at tablet/mobile. *Found in:* `structure.json` (ordered landmarks + headings with y-position and height), the three screenshots, and `containerWidth` in the tokens.
2. **Typography** — the type system. The display font vs body font, the size scale, weights, line-heights, letter-spacing, casing. Type is the single biggest driver of "feels like the same site." *Found in:* `design-tokens.json` → `fontFamilies`, `fontSizes`, `fontWeights`, `typeSamples` (real computed h1–h6/p/a/button), plus the downloaded font files and any font links.
3. **Color & theme** — the palette and mood. Dominant background, text color, surfaces, the one or two accents, gradients, light/dark. *Found in:* `design-tokens.json` → `colors`, `backgrounds`, `gradients`, `page.bodyBackground` — ranked by frequency so the dominant palette is obvious.
4. **Spacing & shape** — the rhythm. The padding/margin/gap scale (usually a 4 or 8px system), section vertical rhythm, border-radius, and box-shadow elevation. This is what makes a clone feel "tight" vs "off." *Found in:* `design-tokens.json` → `spacingScale`, `borderRadii`, `boxShadows`.
5. **Imagery, assets & embeds** — the content surface. Logo, photos, icons/SVGs, illustrations, background images, video/iframe embeds, favicon. *Found in:* `capture/assets/` (downloaded images, inline SVGs, fonts, favicon) and `assets.json` (the manifest + iframes + meta).

A sixth, cross-cutting layer — **motion & interaction** (hovers, scroll reveals, transitions, sticky nav) — usually can't be copied from static capture alone. Read transitions/animations off the rendered DOM where present, watch the screenshots for fold/hero treatment, and recreate the obvious ones by hand. For a video/lead-magnet clone, getting the static design exact matters far more than reproducing every animation.

## Workflow

### 1. Capture (one command — the deterministic half)

Run the engine. It renders the page in headless Chromium, waits for network idle, scrolls to trigger lazy-loaded content, then dumps everything.

```bash
python3 ~/.claude/skills/website-cloner/scripts/extract_site.py "<url>" "<output_dir>"
```

Default `<output_dir>` to `~/website-clones/<slug>/` (e.g. `~/website-clones/stripe-com/`) unless the user says otherwise. The engine writes a `capture/` folder and a `REPORT.md`.

**Setup (one time):** this skill needs Python 3 + Playwright + Chromium. If the capture errors with a missing-browser/module message, run:
```bash
pip install playwright && python3 -m playwright install chromium
```
See the repo README for full setup notes.

### 2. Study the capture (think like a designer)

Read in this order — **the screenshots are the source of truth; the tokens make it exact:**

- `REPORT.md` first — the one-screen summary of all five pillars.
- `capture/screenshot-desktop.png` — look at the *whole page*. Identify the sections in order. This is what you're matching.
- `capture/screenshot-mobile.png` (and tablet) — note how each section reflows.
- `capture/design-tokens.json` — the exact values. The `typeSamples` give you real computed type for h1–h6/p/a/button; `colors`/`backgrounds` are frequency-ranked so the top few ARE the palette.
- `capture/structure.json` — the section order, class names (often self-describing, e.g. `hero_wrap`, `footer_grid`), and pixel heights.
- `capture/assets.json` — what to reuse: image files, inline SVGs (logos/icons live here), font files, font links, iframes.
- `capture/rendered.html` — open it when you need to see exact markup for a tricky section (the post-JS DOM, not raw source). Grep it rather than reading the whole thing.

Then write a short build plan: list the sections top-to-bottom, name the palette and the two fonts, note the container width and spacing unit. This plan is your contract with the original.

### 3. Build the foundation

Create the clone folder (default `<output_dir>/clone/`) as a **self-contained static site** — it must open from `file://` or a trivial static server with zero build step, because it'll be screen-recorded or zipped and handed off.

- `clone/index.html`, `clone/styles.css`, optional `clone/script.js`, and copy `capture/assets/` → `clone/assets/`.
- Start `styles.css` with a `:root` of CSS custom properties straight from the tokens — palette, type scale, spacing scale, radii, shadows. Build the page against these variables so it stays consistent, exactly like the original's own system.
- **Fonts:** if the original uses Google Fonts / Typekit (see `fontLinks`), link the same stylesheet. If it ships its own font files (downloaded into `assets/fonts/`), wire them with `@font-face`. Getting the real fonts in is non-negotiable — wrong fonts is the #1 tell.
- A minimal reset and `box-sizing: border-box`. Match `body` background and text color to `page.bodyBackground` / `page.bodyColor`.

### 4. Build section by section, top to bottom

Go in document order. For each section: look at its slice of the desktop screenshot, find its block in `structure.json`/`rendered.html`, and rebuild it using the token variables and the real assets. Match real text content from the rendered DOM — don't paraphrase the headlines. Use the downloaded images and inline SVGs rather than placeholders. Reproduce gradients verbatim from the `gradients` list.

Default stack is **plain HTML + CSS** (most faithful, zero-build, easiest to screen-record and hand off). Reach for Tailwind or React only if the user asks or the site is genuinely app-like. Whatever the stack, the output must run with no backend.

Then make it responsive to match: use the tablet/mobile screenshots to set breakpoints so it reflows the way the original does.

### 5. QA — visual diff against the original

This is what separates a real clone from a lookalike. Screenshot your clone at the same widths and compare to the originals:

```bash
python3 ~/.claude/skills/website-cloner/scripts/screenshot.py "<output_dir>/clone/index.html" "<output_dir>/clone-desktop.png" 1440
```

Put `clone-desktop.png` next to `capture/screenshot-desktop.png` and read both. Hunt specifically for: wrong font (shape/weight), off colors, spacing that's too loose or tight, mismatched section order, missing imagery, wrong container width. Fix, re-screenshot, repeat until they're hard to tell apart. Do the same at 390px for mobile. **Always run at least one diff pass** — the first build is never exact, and the gap is always in these same few places.

### 6. Deliver

Leave the clone self-contained in `<output_dir>/clone/`. Tell the user the path and how to view it (`open <output_dir>/clone/index.html`, or `cd <output_dir>/clone && python3 -m http.server`). Because it's static, any host (Netlify, Vercel, GitHub Pages, Cloudflare Pages, or a plain web server) can serve it as a lead magnet.

For deeper rebuild craft — translating computed values cleanly, handling gradients/shadows/webfonts, and the usual fidelity traps — read `references/rebuild-guide.md`.

## Responsible use

Cloning is a legitimate, everyday design tool: rebuilding your own site, recreating a layout for a portfolio or sales demo, reverse-engineering for learning, or showing a prospect "I can build this." Stay on the right side of it:

- **Don't pass someone else's brand off as your own**, and don't republish a competitor's live site as if it were yours. For a lead magnet, swap their logo/wordmark and brand-specific copy for placeholders or your own — clone the *design system and layout*, not their identity.
- It's a demo/educational asset, not a hijack of their content. Keep client-facing clones clearly framed as demonstrations.
- If a site obviously gates its content (login walls, paywalled material), don't try to capture behind the wall.

These are guardrails, not roadblocks — the common cases (your own sites, design study, demo builds, lead-magnet templates) are all fine.
