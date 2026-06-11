# Rebuild guide — turning capture data into a pixel-faithful clone

Read this when you're in the rebuild (step 4) and QA (step 5) phases and want the craft details. The SKILL.md gives the workflow; this gives the technique.

## Table of contents
- [Translating tokens into a `:root`](#translating-tokens-into-a-root)
- [Typography — the biggest fidelity lever](#typography--the-biggest-fidelity-lever)
- [Color & gradients](#color--gradients)
- [Spacing, container, and layout](#spacing-container-and-layout)
- [Imagery, SVGs, and embeds](#imagery-svgs-and-embeds)
- [Motion & interaction](#motion--interaction)
- [The fidelity traps (where clones drift)](#the-fidelity-traps-where-clones-drift)
- [QA diff loop](#qa-diff-loop)

## Translating tokens into a `:root`

The original site has its own design system; mirror it as CSS variables so your clone is internally consistent the same way. Pull from `design-tokens.json`:

```css
:root {
  /* color — take the top few from colors/backgrounds; they ARE the palette */
  --bg: rgb(250, 249, 245);
  --ink: rgb(20, 20, 19);
  --muted: rgb(135, 134, 127);
  --accent: rgb(217, 119, 87);
  /* type */
  --font-display: "Anthropic Sans", Arial, sans-serif;
  --font-body: "Anthropic Serif", Georgia, serif;
  /* spacing — the recurring values reveal the unit (here a 4/8 system) */
  --space-1: 4px; --space-2: 8px; --space-3: 16px; --space-4: 24px; --space-6: 32px;
  --radius: 8px; --radius-lg: 16px;
  --container: 1440px;
}
```

Frequency ranking does the hard work: the highest-count color/background is the page's dominant tone, the next one or two are surfaces, and a low-count but saturated color is usually the accent (CTA buttons, links). Don't invent values that aren't in the list.

## Typography — the biggest fidelity lever

Wrong type is the #1 reason a clone reads as "off" even when colors are right. Get this exactly:

- **Identify the two roles:** a display/heading font and a body font (sometimes one family at different weights). `typeSamples` gives you the real computed font-family, size, weight, line-height, and letter-spacing for h1–h6/p/a/button — copy those verbatim into your rules rather than guessing a scale.
- **Get the actual font files loaded:**
  - Google Fonts / Adobe Fonts: `assets.json → fontLinks` has the stylesheet URL — link the identical one in `<head>`.
  - Self-hosted: the real files are in `assets/fonts/` (woff2). Wire each with `@font-face`, matching `font-weight`/`font-style`, and reference via your `--font-*` variables.
  - If a font is proprietary and didn't download, substitute the closest free equivalent (e.g. a geometric sans for a geometric sans) and note it — but check `fontLinks`/`assets/fonts/` first, the real file is usually there.
- Sizes from the engine are computed pixels (e.g. `60.8653px`) — round sensibly (`61px`) or, better, set them in `rem` if you want the clone to scale, but keep the visual size identical.
- Don't forget `letter-spacing` and `text-transform` — uppercase tracked labels are a common signature detail.

## Color & gradients

- Keep colors in the original's own format where it helps (the engine may report `rgb(...)`, `rgba(...)`, or `color(srgb ...)`). Modern `color(srgb ...)` values can be kept as-is for fidelity or converted to the nearest hex/rgb if you need broader support.
- Gradients are captured verbatim in `gradients` — paste the full `linear-gradient(...)`/`radial-gradient(...)` string into your CSS rather than rebuilding it by eye. Gradient angle and stops are exactly the kind of thing the eye gets wrong.
- Match `box-shadow` strings from `boxShadows` literally; layered shadows (two or three stacked) are what make cards feel lifted the same way.

## Spacing, container, and layout

- The recurring values in `spacingScale` expose the unit. If you see 4/8/16/24/32 dominating, it's an 8px system — build to it. Odd one-off values (e.g. `31.4776px`) are usually computed from `rem`/`%`/flex and don't need to be matched literally; match the *visual* gap from the screenshot.
- `containerWidth` is your content max-width. Wrap sections in a centered container at that width with consistent side padding; this single thing fixes a lot of "everything's slightly wrong" drift.
- Read alignment off the desktop screenshot: is the hero centered or left-aligned? Is content a single column, a 2-up, a 3- or 4-up grid? Rebuild with fl/grid to match. `structure.json` heights tell you how tall each section is so you can sanity-check your vertical rhythm.
- Use the tablet/mobile screenshots to place breakpoints. Match where columns collapse to one and where the nav becomes a hamburger.

## Imagery, SVGs, and embeds

- Use the **downloaded files**, not placeholders — `assets/images/` for photos and `assets/svg/inline-*.svg` for inline icons and (very often) the logo. Open a few inline SVGs to find the logo; it's usually one of the first.
- For `<img>`, preserve intrinsic aspect ratio and the object-fit behavior you see in the screenshot (cover vs contain).
- Background images live in `assets/images/` too (sourced from CSS `background-image`); apply them with the same `background-size`/`position` you observe.
- iframes/embeds (`assets.json → iframes`) — for a static clone, either embed the same iframe `src` if it's public (e.g. a YouTube embed) or drop in a static poster image standing in for it. Don't fake interactivity you can't deliver in a handoff asset.
- **Lead-magnet swap:** when the deliverable is given away, replace the original logo/wordmark and any brand-identifying copy with placeholders or your own brand. Clone the design system, not the identity.

## Motion & interaction

Static capture can't fully record motion, so recreate the high-impact, obvious ones by hand:

- **Transitions/hovers:** grep `rendered.html`/inspect for `transition` declarations; the common pattern is a 150–250ms ease on color/transform for links and buttons. Add tasteful hover states even where you can't measure them — a clone with dead buttons feels fake on camera.
- **Scroll reveals & sticky nav:** if the screenshots/markup show a fixed/sticky header or fade-up-on-scroll sections, add a small IntersectionObserver reveal and `position: sticky`. Keep it subtle; honor `prefers-reduced-motion`.
- Don't chase every micro-animation. For a video/lead-magnet, exact static design + a few smooth hovers/reveals beats a twitchy approximation.

## The fidelity traps (where clones drift)

In QA, these are almost always the culprits — check them first:

1. **Font** — wrong family or weight. Verify the real font actually loaded (Network/computed style), not a fallback.
2. **Container width / side padding** — content too wide or too narrow throws off everything downstream.
3. **Spacing rhythm** — sections too loose or too tight vs the screenshot.
4. **Accent color** — the CTA/link color slightly off, or applied to the wrong elements.
5. **Section order / a missing section** — easy to skip a band; walk the screenshot top-to-bottom against your build.
6. **Shadows & radius** — flat where the original has elevation, or sharp where it's rounded.

## QA diff loop

```bash
# screenshot the clone at the original's widths
python3 ~/.claude/skills/website-cloner/scripts/screenshot.py "<out>/clone/index.html" "<out>/clone-desktop.png" 1440
python3 ~/.claude/skills/website-cloner/scripts/screenshot.py "<out>/clone/index.html" "<out>/clone-mobile.png" 390
```

Read `clone-desktop.png` and `capture/screenshot-desktop.png` together, run the trap checklist, fix, re-screenshot. Two or three passes usually closes the gap. You're done when you'd have to look twice to tell which is the original.
