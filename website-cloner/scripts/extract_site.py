#!/usr/bin/env python3
"""
extract_site.py — the capture engine for the website-cloner skill.

Given a URL, this performs the DETERMINISTIC half of cloning a website: it
renders the page in a real browser, then pulls out everything a designer needs
to rebuild it faithfully — screenshots at three viewports, the rendered DOM,
ranked design tokens (color / type / spacing / radius / shadow), a structural
outline, and all downloadable assets (images, SVGs, fonts, favicon).

It does NOT rebuild the site. It produces ground-truth inputs so Claude can.

Usage:
    python3 extract_site.py <url> <output_dir> [--max-shots-height 12000]

Output (inside <output_dir>):
    capture/
      screenshot-desktop.png      full page @ 1440
      screenshot-desktop-fold.png first viewport @ 1440x900
      screenshot-tablet.png       full page @ 768
      screenshot-mobile.png       full page @ 390
      rendered.html               post-JS DOM (the real thing to read)
      design-tokens.json          ranked colors/fonts/sizes/spacing/radius/shadow + type samples
      structure.json              ordered outline of landmarks + headings with y/height
      assets.json                 manifest of every asset found + where it saved
      assets/images/  assets/svg/  assets/fonts/  assets/favicon.*
    REPORT.md                     human-readable summary of the above
"""
import sys, os, json, re, hashlib
from urllib.parse import urlparse, urljoin
from playwright.sync_api import sync_playwright

VIEWPORTS = {"desktop": (1440, 900), "tablet": (768, 1024), "mobile": (390, 844)}
MAX_ASSET_BYTES = 8 * 1024 * 1024
MAX_ASSETS_PER_KIND = 80


def slugify(url):
    host = urlparse(url).netloc.replace("www.", "")
    path = urlparse(url).path.strip("/").replace("/", "-")
    s = (host + ("-" + path if path else "")).lower()
    return re.sub(r"[^a-z0-9-]+", "-", s).strip("-") or "site"


def safe_name(url, default_ext=""):
    p = urlparse(url)
    base = os.path.basename(p.path) or "asset"
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base)
    if "." not in base and default_ext:
        base += default_ext
    # de-dupe collisions with a short hash of the full url
    h = hashlib.md5(url.encode()).hexdigest()[:6]
    name, ext = os.path.splitext(base)
    return f"{name}-{h}{ext}"[:120]


# --- JS payloads run inside the page -----------------------------------------

TOKENS_JS = r"""
() => {
  const MAX = 5000;
  const els = Array.from(document.querySelectorAll('body *')).slice(0, MAX);
  const colors={}, backgrounds={}, gradients={}, fontFamilies={}, fontSizes={},
        fontWeights={}, radii={}, shadows={}, spacing={};
  const inc=(o,k)=>{ if(!k||k==='none'||k==='normal')return; o[k]=(o[k]||0)+1; };
  for (const el of els){
    const cs=getComputedStyle(el); const r=el.getBoundingClientRect();
    if (r.width<=0 || r.height<=0) continue;
    inc(colors, cs.color);
    if (cs.backgroundColor && cs.backgroundColor!=='rgba(0, 0, 0, 0)') inc(backgrounds, cs.backgroundColor);
    if (cs.backgroundImage && cs.backgroundImage.includes('gradient')) inc(gradients, cs.backgroundImage);
    inc(radii, cs.borderRadius);
    if (cs.boxShadow && cs.boxShadow!=='none') inc(shadows, cs.boxShadow);
    ['paddingTop','paddingBottom','paddingLeft','paddingRight','marginTop','marginBottom','rowGap','columnGap'].forEach(p=>{
      const v=cs[p]; if(v && v!=='0px') inc(spacing, v);
    });
    const hasText = Array.from(el.childNodes).some(n=>n.nodeType===3 && n.textContent.trim());
    if (hasText){ inc(fontFamilies, cs.fontFamily); inc(fontSizes, cs.fontSize); inc(fontWeights, cs.fontWeight); }
  }
  const samples={};
  ['h1','h2','h3','h4','h5','h6','p','a','button','blockquote','li','small'].forEach(sel=>{
    const e=document.querySelector(sel); if(!e)return; const cs=getComputedStyle(e);
    samples[sel]={fontFamily:cs.fontFamily, fontSize:cs.fontSize, fontWeight:cs.fontWeight,
      lineHeight:cs.lineHeight, letterSpacing:cs.letterSpacing, textTransform:cs.textTransform, color:cs.color};
  });
  const bodyCS=getComputedStyle(document.body);
  const page={ bodyBackground:bodyCS.backgroundColor, bodyColor:bodyCS.color,
    bodyFont:bodyCS.fontFamily, bodyFontSize:bodyCS.fontSize, bodyLineHeight:bodyCS.lineHeight };
  // dominant content container width
  let containerWidth=null; const main=document.querySelector('main,#__next>div,.container,section');
  if(main){ const c=getComputedStyle(main); containerWidth=c.maxWidth!=='none'?c.maxWidth:Math.round(main.getBoundingClientRect().width)+'px'; }
  return {colors,backgrounds,gradients,fontFamilies,fontSizes,fontWeights,radii,shadows,spacing,samples,page,containerWidth};
}
"""

STRUCTURE_JS = r"""
() => {
  const out=[];
  document.querySelectorAll('header,nav,main,section,article,aside,footer,h1,h2,h3,form,table').forEach(el=>{
    const r=el.getBoundingClientRect();
    out.push({
      tag: el.tagName.toLowerCase(),
      id: el.id||null,
      cls: (el.className && el.className.toString) ? el.className.toString().slice(0,140) : null,
      text: /^H[1-3]$/.test(el.tagName) ? (el.innerText||'').trim().slice(0,90) : null,
      y: Math.round(r.top + window.scrollY),
      h: Math.round(r.height)
    });
  });
  return out.sort((a,b)=>a.y-b.y);
}
"""

ASSETS_JS = r"""
() => {
  const abs=u=>{try{return new URL(u, location.href).href}catch(e){return null}};
  const imgs=new Set();
  document.querySelectorAll('img').forEach(i=>{
    if(i.currentSrc) imgs.add(abs(i.currentSrc));
    if(i.src) imgs.add(abs(i.src));
    if(i.srcset) i.srcset.split(',').forEach(s=>imgs.add(abs(s.trim().split(' ')[0])));
  });
  document.querySelectorAll('source[srcset]').forEach(s=>s.srcset.split(',').forEach(x=>imgs.add(abs(x.trim().split(' ')[0]))));
  const bgs=new Set();
  Array.from(document.querySelectorAll('body *')).slice(0,5000).forEach(el=>{
    const b=getComputedStyle(el).backgroundImage;
    if(b && b!=='none' && !b.includes('gradient')){
      const m=b.match(/url\(["']?([^"')]+)["']?\)/g);
      if(m) m.forEach(u=>{const mm=u.match(/url\(["']?([^"')]+)["']?\)/); if(mm) bgs.add(abs(mm[1]));});
    }
  });
  const svgs=[];
  document.querySelectorAll('svg').forEach(s=>{ const h=s.outerHTML; if(h && h.length<24000) svgs.push(h); });
  const fonts = performance.getEntriesByType('resource').map(r=>r.name)
    .filter(n=>/\.(woff2?|ttf|otf|eot)(\?|#|$)/i.test(n));
  const stylesheets=[]; document.querySelectorAll('link[rel="stylesheet"]').forEach(l=>{ if(l.href) stylesheets.push(abs(l.href)); });
  const fontLinks=Array.from(document.querySelectorAll('link[href*="fonts.googleapis"],link[href*="fonts.gstatic"],link[href*="use.typekit"],link[href*="fonts."]')).map(l=>abs(l.href));
  const iframes=[]; document.querySelectorAll('iframe').forEach(f=>{ if(f.src) iframes.push({src:abs(f.src), title:f.title||null}); });
  const favEl=document.querySelector('link[rel~="icon"],link[rel="shortcut icon"],link[rel="apple-touch-icon"]');
  const favicon = favEl ? abs(favEl.href) : abs('/favicon.ico');
  const meta={};
  ['description','og:title','og:description','og:image','theme-color'].forEach(n=>{
    const e=document.querySelector(`meta[name="${n}"],meta[property="${n}"]`); if(e) meta[n]=e.content;
  });
  return { imgs:[...imgs].filter(Boolean), bgs:[...bgs].filter(Boolean), svgs,
    fonts:[...new Set(fonts)], stylesheets, fontLinks, iframes, favicon,
    title: document.title, lang: document.documentElement.lang||'en', meta };
}
"""


def topn(d, n=14):
    return [{"value": k, "count": v} for k, v in sorted(d.items(), key=lambda x: -x[1])[:n]]


def download(request, url, dest_dir, default_ext=""):
    try:
        resp = request.get(url, timeout=20000)
        if not resp.ok:
            return None
        body = resp.body()
        if len(body) > MAX_ASSET_BYTES:
            return None
        os.makedirs(dest_dir, exist_ok=True)
        # infer extension from content-type if missing
        ext = default_ext
        ct = resp.headers.get("content-type", "")
        if "." not in os.path.basename(urlparse(url).path):
            ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
                   "image/svg+xml": ".svg", "image/gif": ".gif", "image/x-icon": ".ico",
                   "font/woff2": ".woff2", "font/woff": ".woff"}.get(ct.split(";")[0], default_ext)
        fname = safe_name(url, ext)
        path = os.path.join(dest_dir, fname)
        with open(path, "wb") as f:
            f.write(body)
        return os.path.relpath(path, os.path.dirname(dest_dir.rstrip("/")))
    except Exception:
        return None


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    url = sys.argv[1]
    if not url.startswith("http"):
        url = "https://" + url
    out_root = os.path.abspath(sys.argv[2])
    cap = os.path.join(out_root, "capture")
    assets_dir = os.path.join(cap, "assets")
    os.makedirs(cap, exist_ok=True)
    print(f"→ Cloning capture for {url}\n  output: {out_root}")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 900},
                                  user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                                              "AppleWebKit/537.36 (KHTML, like Gecko) "
                                              "Chrome/124.0 Safari/537.36"),
                                  device_scale_factor=2)
        page = ctx.new_page()
        page.goto(url, wait_until="networkidle", timeout=60000)
        # trigger lazy-loaded content, then settle back to top
        try:
            page.evaluate("async()=>{for(let y=0;y<document.body.scrollHeight;y+=600){window.scrollTo(0,y);await new Promise(r=>setTimeout(r,40));}window.scrollTo(0,0);}")
            page.wait_for_timeout(800)
        except Exception:
            pass

        # --- screenshots at three widths ---
        print("  • screenshots (desktop / tablet / mobile)")
        page.screenshot(path=os.path.join(cap, "screenshot-desktop.png"), full_page=True)
        page.screenshot(path=os.path.join(cap, "screenshot-desktop-fold.png"), full_page=False)
        for name, (w, h) in (("tablet", VIEWPORTS["tablet"]), ("mobile", VIEWPORTS["mobile"])):
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(500)
            page.screenshot(path=os.path.join(cap, f"screenshot-{name}.png"), full_page=True)
        page.set_viewport_size({"width": 1440, "height": 900})
        page.wait_for_timeout(300)

        # --- rendered DOM ---
        print("  • rendered DOM")
        html = page.content()
        with open(os.path.join(cap, "rendered.html"), "w", encoding="utf-8") as f:
            f.write(html)

        # --- design tokens ---
        print("  • design tokens")
        raw = page.evaluate(TOKENS_JS)
        tokens = {
            "page": raw["page"],
            "containerWidth": raw["containerWidth"],
            "colors": topn(raw["colors"]),
            "backgrounds": topn(raw["backgrounds"]),
            "gradients": topn(raw["gradients"], 8),
            "fontFamilies": topn(raw["fontFamilies"], 8),
            "fontSizes": topn(raw["fontSizes"], 18),
            "fontWeights": topn(raw["fontWeights"], 8),
            "borderRadii": topn(raw["radii"], 10),
            "boxShadows": topn(raw["shadows"], 10),
            "spacingScale": topn(raw["spacing"], 18),
            "typeSamples": raw["samples"],
        }
        with open(os.path.join(cap, "design-tokens.json"), "w") as f:
            json.dump(tokens, f, indent=2)

        # --- structure ---
        print("  • structure outline")
        structure = page.evaluate(STRUCTURE_JS)
        with open(os.path.join(cap, "structure.json"), "w") as f:
            json.dump(structure, f, indent=2)

        # --- assets ---
        print("  • assets (images / svg / fonts / favicon)")
        a = page.evaluate(ASSETS_JS)
        req = ctx.request
        manifest = {"title": a["title"], "lang": a["lang"], "meta": a["meta"],
                    "stylesheets": a["stylesheets"], "fontLinks": a["fontLinks"],
                    "iframes": a["iframes"], "images": [], "backgrounds": [],
                    "fonts": [], "favicon": None, "inlineSvgCount": len(a["svgs"])}

        for u in a["imgs"][:MAX_ASSETS_PER_KIND]:
            rel = download(req, u, os.path.join(assets_dir, "images"))
            manifest["images"].append({"src": u, "local": rel})
        for u in a["bgs"][:MAX_ASSETS_PER_KIND]:
            rel = download(req, u, os.path.join(assets_dir, "images"))
            manifest["backgrounds"].append({"src": u, "local": rel})
        for u in a["fonts"][:40]:
            rel = download(req, u, os.path.join(assets_dir, "fonts"))
            manifest["fonts"].append({"src": u, "local": rel})
        if a["favicon"]:
            manifest["favicon"] = {"src": a["favicon"],
                                   "local": download(req, a["favicon"], os.path.join(assets_dir, "favicon"))}
        # inline SVGs saved as files (logos/icons frequently live here)
        if a["svgs"]:
            svg_dir = os.path.join(assets_dir, "svg")
            os.makedirs(svg_dir, exist_ok=True)
            for i, s in enumerate(a["svgs"][:60]):
                with open(os.path.join(svg_dir, f"inline-{i:02d}.svg"), "w", encoding="utf-8") as f:
                    f.write(s)
            manifest["inlineSvgDir"] = "assets/svg"

        with open(os.path.join(cap, "assets.json"), "w") as f:
            json.dump(manifest, f, indent=2)

        browser.close()

    write_report(out_root, url, tokens, structure, manifest)
    print(f"\n✓ Capture complete. Read REPORT.md, then the screenshots + design-tokens.json to rebuild.")


def write_report(out_root, url, tokens, structure, manifest):
    L = []
    L.append(f"# Capture report — {url}\n")
    L.append(f"**Title:** {manifest['title']}  ·  **Lang:** {manifest['lang']}\n")
    L.append("## Screenshots (ground truth — read these first)\n")
    for n in ["desktop", "desktop-fold", "tablet", "mobile"]:
        L.append(f"- `capture/screenshot-{n}.png`")
    L.append("\n## Palette (most-used first)\n")
    for c in tokens["colors"][:6]:
        L.append(f"- text `{c['value']}` ×{c['count']}")
    for c in tokens["backgrounds"][:6]:
        L.append(f"- bg `{c['value']}` ×{c['count']}")
    if tokens["gradients"]:
        L.append("\n**Gradients:**")
        for g in tokens["gradients"][:4]:
            L.append(f"- `{g['value'][:120]}`")
    L.append("\n## Typography\n")
    L.append(f"- Body: {tokens['page']['bodyFont']} @ {tokens['page']['bodyFontSize']} / lh {tokens['page']['bodyLineHeight']}")
    L.append("- Families: " + ", ".join(f"`{f['value'][:50]}`" for f in tokens["fontFamilies"][:4]))
    L.append("- Sizes: " + ", ".join(f"{s['value']}" for s in tokens["fontSizes"][:10]))
    for sel in ["h1", "h2", "h3", "p", "a", "button"]:
        s = tokens["typeSamples"].get(sel)
        if s:
            L.append(f"  - `{sel}`: {s['fontSize']} / {s['fontWeight']} / {s['fontFamily'][:40]} / lh {s['lineHeight']}")
    L.append("\n## Spacing & shape\n")
    L.append(f"- Container width: {tokens['containerWidth']}")
    L.append("- Spacing values: " + ", ".join(s["value"] for s in tokens["spacingScale"][:10]))
    L.append("- Radii: " + ", ".join(r["value"] for r in tokens["borderRadii"][:6]))
    if tokens["boxShadows"]:
        L.append("- Shadows: " + "; ".join(f"`{s['value'][:60]}`" for s in tokens["boxShadows"][:3]))
    L.append("\n## Structure (top → bottom)\n")
    for s in structure:
        if s["tag"] in ("header", "nav", "section", "main", "footer", "form", "table") or s["text"]:
            label = f"**{s['tag']}**"
            if s["text"]:
                label += f" — “{s['text']}”"
            if s["cls"]:
                label += f"  `{s['cls'][:60]}`"
            L.append(f"- y={s['y']:>5} h={s['h']:>4}  {label}")
    L.append("\n## Assets\n")
    L.append(f"- Images: {len(manifest['images'])}  ·  Background images: {len(manifest['backgrounds'])}  ·  Inline SVGs: {manifest['inlineSvgCount']}")
    L.append(f"- Font files: {len(manifest['fonts'])}  ·  Font/CSS links: {len(manifest['fontLinks'])}")
    if manifest["fontLinks"]:
        for fl in manifest["fontLinks"][:6]:
            L.append(f"  - `{fl}`")
    L.append(f"- Stylesheets: {len(manifest['stylesheets'])}  ·  iframes/embeds: {len(manifest['iframes'])}")
    for ifr in manifest["iframes"][:6]:
        L.append(f"  - embed `{ifr['src']}`")
    L.append("\n_All asset paths and the full token lists are in `capture/assets.json` and `capture/design-tokens.json`._\n")
    with open(os.path.join(out_root, "REPORT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    main()
