#!/usr/bin/env python3
"""Builds whysid.com from posts/*.md and site.md into site/.

Standard library only, plus Pillow for the share-card images.
Run:  python3 build.py
"""
import html
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
POSTS = ROOT / "posts"
FONTS = ROOT / "fonts"
OUT = ROOT / "site"

# ---------------------------------------------------------------- parsing


def read_front_matter(text):
    """Split '---\\nkey: value\\n---\\nbody' into (dict, body)."""
    meta, body = {}, text
    if text.startswith("---"):
        _, fm, body = text.split("---", 2)
        current = None
        for line in fm.splitlines():
            if not line.strip():
                continue
            if line.startswith("  ") and current:
                k, _, v = line.strip().partition(":")
                meta[current][k.strip()] = v.strip()
            else:
                k, _, v = line.partition(":")
                k, v = k.strip(), v.strip()
                if v == "":
                    meta[k] = {}
                    current = k
                else:
                    meta[k] = v
                    current = None
    return meta, body.strip()


def smart(t):
    """Curly quotes and apostrophes, leaving link URLs untouched."""
    parts = re.split(r"(\]\(https?://[^\s)]+\))", t)
    for i in range(0, len(parts), 2):
        p = parts[i]
        p = re.sub(r"(?<=\w)'", "\u2019", p)
        p = re.sub(r"'(?=\w)", "\u2018", p)
        p = p.replace("'", "\u2019")
        p = re.sub(r'(^|[\s(\[])"', "\\1\u201c", p)
        p = p.replace('"', "\u201d")
        parts[i] = p
    return "".join(parts)


def inline(md):
    """Escape HTML, then turn [text](url), **bold** and *italic* into tags."""
    s = html.escape(smart(md), quote=False)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", s)
    return s


def strip_md(md):
    s = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"\1", md)
    return s.replace("**", "").replace("*", "")


def slugify(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "post"


def first_sentence(text, limit=140):
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    s = m.group(1) if m else text
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "\u2026"


def load_site():
    meta, intro = read_front_matter((ROOT / "site.md").read_text(encoding="utf-8"))
    meta.setdefault("socials", {})
    meta["domain"] = meta.get("domain", "").rstrip("/")
    def intro_line(l):
        m = re.match(r"Built an? (\w)(.*)$", l)
        if not m:
            return f"<p>{inline(l)}</p>"
        short = m.group(1).upper() + m.group(2)
        return f'<p><span class="full">{inline(l)}</span><span class="short">{inline(short)}</span></p>'
    raw = [l.strip() for l in intro.splitlines() if l.strip()]
    meta["intro_html"] = '<div class="intro">' + "".join(intro_line(l) for l in raw) + "</div>"
    meta["intro_lines"] = [html.unescape(re.sub(r"<[^>]+>", "", inline(l))) for l in raw]
    return meta


def load_posts():
    posts = []
    for path in sorted(POSTS.glob("*.md")):
        meta, body = read_front_matter(path.read_text(encoding="utf-8"))
        if "title" not in meta or "date" not in meta:
            sys.exit(f"{path.name}: needs 'title' and 'date' in the front matter")
        paras, question = [], None
        for block in re.split(r"\n\s*\n", body):
            block = block.strip()
            if not block:
                continue
            if block.startswith("?"):
                question = block.lstrip("? ").strip()
            else:
                paras.append(block)
        plain = " ".join(strip_md(p) for p in paras)
        post = {
            "title": smart(meta["title"].strip()),
            "date": datetime.strptime(meta["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc),
            "slug": meta.get("slug") or slugify(meta["title"]),
            "paras_html": [inline(p) for p in paras],
            "plain": plain,
            "first": first_sentence(plain) if plain else "",
            "question": question,
            "picture": None,
            "alt": meta.get("alt", "").strip(),
            "words": len(plain.split()),
        }
        if meta.get("picture"):
            pic = path.parent / meta["picture"].strip()
            if not pic.exists():
                sys.exit(f"{path.name}: picture {pic.name} not found next to the post")
            if not post["alt"]:
                sys.exit(f"{path.name}: a post with a picture needs an 'alt' line")
            post["picture"] = pic
        posts.append(post)
    posts.sort(key=lambda p: p["date"], reverse=True)
    slugs = [p["slug"] for p in posts]
    if len(slugs) != len(set(slugs)):
        sys.exit("two posts share a slug; add a 'slug:' line to one of them")
    return posts


# ---------------------------------------------------------------- html

CSS = """
@font-face{font-family:A;src:url(/fonts/a.woff2) format("woff2");font-weight:200 800;font-style:normal;font-display:swap}
:root{--bg:#f7f5f0;--fg:#1c1b19;--mute:#6b6761;--line:#cbc6bd;--faint:#dfdbd3;--accent:#b8401f;--w:360;--s:15px;color-scheme:light dark}
@media(prefers-color-scheme:dark){:root{--bg:#151412;--fg:#dcd8cf;--mute:#a39e95;--line:#4b4842;--faint:#363430;--accent:#e8734d;--w:340}}
*{box-sizing:border-box}
html{background:var(--bg);color:var(--fg);font:400 20px/1.6 A,"Helvetica Neue",Arial,sans-serif;font-variation-settings:"wght" var(--w);font-weight:var(--w);-webkit-text-size-adjust:100%;-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale}
body{margin:0;padding:64px 24px 56px;max-width:688px;margin-inline:auto;animation:in .15s ease-out}
@keyframes in{from{opacity:0}to{opacity:1}}
@media(prefers-reduced-motion:reduce){body{animation:none}}
p,h1{margin:0}
a{color:inherit;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:4px;text-decoration-color:var(--line);transition:text-decoration-color .15s,color .15s}
:focus-visible{outline:2px solid var(--accent);outline-offset:3px;border-radius:2px}
::selection{background:var(--accent);color:var(--bg)}
h1,.t,.list span{text-wrap:balance}p{text-wrap:pretty}
@font-face{font-family:M;src:url(/fonts/m.woff2) format("woff2");font-weight:200 800;font-style:normal;font-display:swap}
time{font-family:M,ui-monospace,Menlo,Consolas,monospace;font-variant-numeric:tabular-nums;letter-spacing:-.02em;word-spacing:-.3em}
a:hover{text-decoration-color:currentColor}
.t{font-size:var(--s);line-height:1.4;color:var(--mute);margin-bottom:24px}
.t time{white-space:nowrap;font-size:.93em}
.pic{display:block;width:100%;height:auto;aspect-ratio:4/3;object-fit:cover;border-radius:4px;margin-bottom:24px}
.body p+p{margin-top:1em}
.share{margin-top:32px;font-size:var(--s);line-height:1.5}
.share a{color:var(--mute);text-decoration-color:var(--line)}
.id{margin-top:56px;font-size:var(--s);line-height:1.4;color:var(--mute)}
.id a{text-decoration:none}.id a:hover{text-decoration:underline}
.t time{display:block;margin-bottom:6px}
.t h1{font-size:1.4rem;line-height:1.25;color:var(--fg);margin:0}
.top{margin-bottom:40px;font-size:var(--s);line-height:1.4}
.me{font-weight:600;font-variation-settings:"wght" 600;color:var(--fg);text-decoration:none}
.me .dot{color:var(--accent)}
.next{margin-top:56px;line-height:1.4}
.next span{display:block;margin-bottom:4px;font-size:var(--s);color:var(--mute)}
.next a{font-size:.9em}
a{-webkit-tap-highlight-color:transparent}
a:active,.share a:active,.list a:active span{color:var(--accent);text-decoration-color:currentColor;transition:none}.me:active{color:var(--fg)}
@media(hover:hover){a:hover,.share a:hover,.list a:hover span{color:var(--accent);text-decoration-color:currentColor}.me:hover{color:var(--fg)}.list a span{transition:color .15s,text-decoration-color .15s}}
h1{font-size:28px;line-height:1.2;font-weight:600;font-variation-settings:"wght" 600;margin-bottom:16px}
h1 .dot{color:var(--accent);display:inline-block}
h1.blink .dot{animation:blink 1.2s ease-in-out .6s 1,breathe 5s ease-in-out 2.4s 4}
h1.still .dot{animation:none}
@keyframes blink{0%,100%{opacity:1}18%{opacity:.12}36%{opacity:1}54%{opacity:.12}72%{opacity:1}}
@keyframes breathe{0%,100%{opacity:1}50%{opacity:.45}}
@media(prefers-reduced-motion:reduce){h1.blink .dot{animation:none}}
.intro p+p{font-size:var(--s);line-height:1.5;color:var(--mute)}
.intro .short{display:none}
@media(max-width:395px){.intro .full{display:none}.intro .short{display:inline}}.intro p:nth-child(2){margin-top:16px}.intro p+p+p{margin-top:8px}
.soc{margin:32px 0 64px;font-size:var(--s);line-height:1.5;color:var(--mute);display:flex;gap:20px;flex-wrap:wrap}
.soc a.ok{color:var(--accent);text-decoration:none}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.list{display:flex;flex-direction:column}
.list a{display:flex;align-items:baseline;gap:16px;min-height:44px;padding:8px 0;text-decoration:none}
.list a span{font-size:.9em;line-height:1.4;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:4px;text-decoration-color:var(--faint)}
.list a:hover span{text-decoration-color:currentColor}
.list a time{flex:none;width:6.6em;font-size:calc(var(--s) * .93);line-height:1.4;color:var(--mute);white-space:nowrap}
@media(max-width:699px){.list{gap:20px}.list a{flex-direction:column;align-items:flex-start;gap:4px;padding:0;min-height:0}.list a time{width:auto;line-height:1.2}.list a span{line-height:1.3}}
@media(min-width:700px){:root{--s:clamp(16px,.25vw + 13px,18px)}html{font-size:clamp(21px,.45vw + 15.5px,23px);line-height:1.65}body{max-width:calc(30.5em + 48px);padding:112px 24px 96px}h1{font-size:clamp(32px,1.2vw + 17px,40px)}.soc{gap:24px}.intro p+p+p{margin-top:4px}}
.work{text-align:center;position:relative;isolation:isolate;--track:#000}
@media(prefers-color-scheme:dark){.work{--track:#fff}}
.track{position:absolute;left:0;top:0;overflow:visible;pointer-events:none;z-index:-1}
.track path{fill:none;stroke:var(--track);stroke-width:5;stroke-linejoin:round;stroke-linecap:round}
.track .tip{transition:opacity .25s}.track .tip.off{opacity:0}
.work.on section:first-of-type{margin-top:104px}
.work.on section+section::before{visibility:hidden}
.work .top{margin-bottom:48px}
.work .lede{text-wrap:balance}
.work section{margin-top:52px}
.work section+section::before{content:"";display:block;width:32px;height:1px;background:var(--line);margin:0 auto 52px}
.work .pic{display:block;width:100%;height:auto;margin:0 auto 24px;border-radius:14px;background:var(--faint);object-fit:cover;filter:saturate(.9);outline:1px solid rgba(128,120,108,.18);outline-offset:-1px}
.work .pic.tall{width:72%}
.work .chat{container-type:inline-size;aspect-ratio:3/2;display:flex;flex-direction:column;overflow:hidden;background:#fff;color:#111;filter:none;text-align:left;font-weight:400;font-variation-settings:normal;font-family:Roboto,"Helvetica Neue",Arial,sans-serif}
.chat .bar{flex:none;background:#0a7cff;color:#fff;padding:2.6cqw 4.5cqw;position:relative;z-index:1}
.chat .bar b,.chat .bar i{display:block;font-style:normal;font-size:3.9cqw;line-height:1.3;font-weight:600}
.chat .bar i{font-size:2.9cqw;font-weight:400;opacity:.85}
.chat .log{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:flex-end;padding:0 4.5cqw 3.4cqw}
.chat .m{margin-top:1.4cqw;display:grid;grid-template-rows:1fr;flex:none;justify-items:start}
.chat .m p{min-height:0;overflow:hidden;margin:0;font-size:3.9cqw;line-height:1.36;white-space:nowrap;background:#ececee;border-radius:3.6cqw;padding:0 3.6cqw}
.chat .m p::before,.chat .m p::after{content:"";display:block;height:1.9cqw}
.chat .m p{flex-shrink:0}.chat .own{justify-items:end}.chat .own p{background:#0a7cff;color:#fff}
.work .eyes{container-type:inline-size;aspect-ratio:3/2;display:flex;align-items:center;justify-content:center;background:#2a1a0e;filter:none}
.eyes div{display:flex;gap:7.5cqw}.eyes i{width:4cqw;height:12.5cqw;border-radius:2cqw;background:#f6b27a}
.work .ph{display:flex;align-items:center;justify-content:center;aspect-ratio:3/2;border-radius:14px;background:var(--faint);color:var(--mute);font-size:var(--s);padding:24px;margin-bottom:24px}
.work h2{margin:0 0 6px;font-size:1.25rem;line-height:1.3;font-weight:600;font-variation-settings:"wght" 600}
.work .say{max-width:23em;margin:0 auto 10px;text-wrap:balance}
.work .say strong{font-weight:600;font-variation-settings:"wght" 600}
.work .facts{font-size:var(--s);line-height:1.5;color:var(--mute);text-wrap:balance}
.work .facts span{display:block}
@media(min-width:700px){.work .top{margin-bottom:64px}.work section{margin-top:72px}.work section+section::before{margin-bottom:72px}.work .pic{width:540px}.work .pic.tall{width:380px}}
@media(prefers-reduced-motion:reduce){.chat [class*="m m"]{display:none}}
@media(prefers-reduced-motion:no-preference){.eyes div{animation:look 9s ease-in-out infinite}.eyes i{animation:lid 9s ease-in-out infinite}@keyframes look{0%,16%{transform:none}20%,34%{transform:translateX(-17cqw)}40%,54%{transform:translateX(17cqw)}60%,66%{transform:none}71%,88%{transform:translateY(15cqw)}94%,100%{transform:none}}@keyframes lid{0%,5%{transform:scaleY(.06)}8%,11%{transform:none}12.5%{transform:scaleY(.06)}14%,36%{transform:none}37.5%{transform:scaleY(.06)}39%,76%{transform:none}77.5%{transform:scaleY(.06)}79%,80%{transform:none}81.5%{transform:scaleY(.06)}83%,96%{transform:none}99%,100%{transform:scaleY(.06)}}.chat [class*="m m"]{animation:15s ease-out infinite}@keyframes m1{0%{grid-template-rows:0fr;margin-top:0;opacity:0}1.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m1{animation-name:m1}@keyframes m2{0%,10%{grid-template-rows:0fr;margin-top:0;opacity:0}11.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m2{animation-name:m2}@keyframes m3{0%,20%{grid-template-rows:0fr;margin-top:0;opacity:0}21.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m3{animation-name:m3}@keyframes m4{0%,30%{grid-template-rows:0fr;margin-top:0;opacity:0}31.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m4{animation-name:m4}@keyframes m5{0%,40%{grid-template-rows:0fr;margin-top:0;opacity:0}41.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m5{animation-name:m5}@keyframes m6{0%,50%{grid-template-rows:0fr;margin-top:0;opacity:0}51.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m6{animation-name:m6}@keyframes m7{0%,60%{grid-template-rows:0fr;margin-top:0;opacity:0}61.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m7{animation-name:m7}@keyframes m8{0%,70%{grid-template-rows:0fr;margin-top:0;opacity:0}71.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m8{animation-name:m8}@keyframes m9{0%,80%{grid-template-rows:0fr;margin-top:0;opacity:0}81.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m9{animation-name:m9}@keyframes m10{0%,90%{grid-template-rows:0fr;margin-top:0;opacity:0}91.8%,100%{grid-template-rows:1fr;margin-top:1.4cqw;opacity:1}}.chat .m10{animation-name:m10}@keyframes blink{50%{opacity:.15}}.track .tip.go{animation:blink 1.1s ease-in-out infinite}}
@media print{:root{--bg:#fff;--fg:#000;--mute:#555;--line:#999}body{padding:0;max-width:none;animation:none}.share,.next{display:none}.body a::after{content:" (" attr(href) ")";font-size:.8em;color:#555}.pic{max-width:60%}}
"""

COPY_JS = """<span class="sr" aria-live="polite"></span>
<script>document.querySelectorAll('a[data-copy]').forEach(function(a){a.addEventListener('click',function(e){if(!navigator.clipboard)return;e.preventDefault();var t=a.textContent;navigator.clipboard.writeText(a.dataset.copy).then(function(){a.textContent='Copied';a.classList.add('ok');document.querySelector('.sr').textContent='Email address copied';setTimeout(function(){a.textContent=t;a.classList.remove('ok')},1600)},function(){location.href=a.href})})})</script>"""

# X's share link can carry words and a link but never a picture. So phones hand the picture and
# link to the share sheet, and computers copy the picture, then open X for it to be pasted.
# Anything that fails falls back to the plain link.
SHARE_JS = r"""<script>(function(){var a=document.querySelector('.share a'),name=a.textContent,file,done;
function load(){return file||(file=fetch(a.dataset.image).then(function(r){if(!r.ok)throw 0;return r.blob()}).then(function(b){return new File([b],a.dataset.image.split('/').pop(),{type:'image/png'})}).catch(function(e){file=null;throw e}))}
function open(){var w=window.open(a.href,'_blank');if(w)w.opener=null;return w}
function plain(){if(!open())location.href=a.href}
function say(t){a.textContent=t}
new IntersectionObserver(function(e,o){if(e[0].isIntersecting){o.disconnect();load().catch(function(){})}},{rootMargin:'200px'}).observe(a);
a.addEventListener('click',function(e){if(done||e.metaKey||e.ctrlKey||e.shiftKey)return;
if(matchMedia('(pointer:coarse)').matches&&navigator.canShare&&navigator.share){e.preventDefault();
load().then(function(f){var d={files:[f],text:a.dataset.text};if(!navigator.canShare(d))throw 0;return navigator.share(d)}).catch(function(x){if(!x||x.name!=='AbortError')plain()});return}
if(!navigator.clipboard||!window.ClipboardItem)return;e.preventDefault();
load().then(function(f){return navigator.clipboard.write([new ClipboardItem({'image/png':f})])}).then(function(){say('Image copied. Paste it into your post');
setTimeout(function(){if(open())setTimeout(function(){say(name)},6000);else{done=true;say('Image copied. Open X and paste it')}},1400)},plain)})})()</script>"""

ANALYTICS = """<script>window.goatcounter={no_onload:false,allow_local:false,path:function(p){var r=goatcounter.get_query('r');return location.pathname+(r?'?r='+encodeURIComponent(r):'')}}</script>
<script data-goatcounter="https://{code}.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>"""


def page(site, title, desc, url, image, body, feed=True):
    analytics = ANALYTICS.replace("{code}", site["goatcounter"]) if site.get("goatcounter") else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#f7f5f0" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#151412" media="(prefers-color-scheme: dark)">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc, quote=True)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article">
<meta property="og:title" content="{html.escape(title, quote=True)}">
<meta property="og:description" content="{html.escape(desc, quote=True)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{image}">
<meta property="og:image:secure_url" content="{image}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{html.escape(title, quote=True)}">
<meta property="og:site_name" content="{html.escape(site['name'], quote=True)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(title, quote=True)}">
<meta name="twitter:description" content="{html.escape(desc, quote=True)}">
<meta name="twitter:image" content="{image}">
<link rel="alternate" type="application/rss+xml" title="{html.escape(site['name'], quote=True)}" href="/feed.xml">
<link rel="preload" href="/fonts/a.woff2" as="font" type="font/woff2" crossorigin>
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" href="/favicon-32.png" type="image/png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<style>{CSS}</style>
</head>
<body ontouchstart="">
{body}
{analytics}
</body>
</html>
"""


def render_post(site, post, following):
    url = f"{site['domain']}/{post['slug']}/"
    parts = [f'<p class="top"><a class="me" href="/">{html.escape(site["name"])}<span class="dot">.</span></a></p>']
    if post["picture"]:
        parts.append(f'<img class="pic" src="/{post["slug"]}/picture.jpg" alt="{html.escape(post["alt"], quote=True)}" width="1200" height="900">')
    parts.append(f'<div class="t"><time datetime="{post["date"]:%Y-%m-%d}">{post["date"]:%d %b %y}</time><h1>{html.escape(post["title"])}</h1></div>')
    paras = list(post["paras_html"])
    parts.append('<div class="body">' + "".join(f"<p>{p}</p>" for p in paras) + "</div>")
    share = "https://x.com/intent/post?text=" + quote(post["title"]) + "&url=" + quote(url, safe="") + "&via=sidvent"
    text = html.escape(f"{html.unescape(post['title'])} {url} via @sidvent", quote=True)
    parts.append(f'<p class="share" aria-live="polite"><a href="{html.escape(share, quote=True)}" target="_blank" rel="noopener" data-image="/og/{post["slug"]}-square.png" data-text="{text}">Share on X</a></p>')
    if following:
        parts.append(f'<p class="next"><span>Read next</span><a href="/{following["slug"]}/">{html.escape(following["title"])}</a></p>')
    desc = post["first"] or post["title"]
    return page(site, post["title"], desc, url, f"{site['domain']}/og/{post['slug']}.jpg", "\n".join(parts) + SHARE_JS)


def render_home(site, posts):
    blink = ' class="blink"' if site.get("dot_blink", "").lower() in ("yes", "true", "on") else ""
    parts = [f'<h1{blink}>{html.escape(site["name"])}<span class="dot">.</span></h1>', site["intro_html"]]
    if blink:
        parts.append("<script>(function(){var h=document.querySelector('h1.blink');function s(){h.classList.add('still')}addEventListener('scroll',s,{once:true,passive:true})})()</script>")
    if site["socials"]:
        links = []
        for n, u in site["socials"].items():
            if u.startswith("mailto:"):
                links.append(f'<a href="{html.escape(u, quote=True)}" data-copy="{html.escape(u[7:], quote=True)}">{html.escape(n)}</a>')
            else:
                links.append(f'<a href="{html.escape(u, quote=True)}">{html.escape(n)}</a>')
        parts.append('<p class="soc">' + "".join(links) + "</p>")
        parts.append(COPY_JS)
    rows = "".join(
        f'<a href="/{p["slug"]}/"><time datetime="{p["date"]:%Y-%m-%d}">{p["date"]:%d %b %y}</time><span>{html.escape(p["title"])}</span></a>'
        for p in posts
    )
    parts.append(f'<div class="list">{rows}</div>')
    desc = " ".join(site["intro_lines"])
    return page(site, site["name"], desc, site["domain"] + "/", f"{site['domain']}/og/home.jpg", "\n".join(parts))


def load_work():
    """work.md: '## Name' sections with photo/brief/facts lines (or embed: for one drawn on the page), then text."""
    path = ROOT / "work.md"
    if not path.exists():
        return None
    meta, body = read_front_matter(path.read_text(encoding="utf-8"))
    items = []
    for block in re.split(r"^## ", body, flags=re.M)[1:]:
        head, _, text = block.strip().partition("\n\n")
        lines = head.splitlines()
        item = {"name": lines[0].strip(), "text": text.strip()}
        for l in lines[1:]:
            k, _, v = l.partition(":")
            item[k.strip()] = v.strip()
        items.append(item)
    return {"intro": [l.strip() for l in meta["intro"].split("|")], "items": items}


# The line that runs down the work page, like the one the college robot followed.
TRACK_JS = r'''<script>(()=>{const m=document.querySelector('.work'),N='http://www.w3.org/2000/svg',E=n=>document.createElementNS(N,n),s=E('svg'),p=E('path'),t=E('path'),still=matchMedia('(prefers-reduced-motion:reduce)').matches,S=8;let L=0,Y=[],q=0,at=0,from=0;
s.setAttribute('class','track');s.setAttribute('aria-hidden','true');t.setAttribute('class','tip go');t.setAttribute('d','M-8.5 -5L0 4L8.5 -5');s.append(p);if(!still)s.append(t);m.prepend(s);m.classList.add('on');
function box(e){let x=0,y=0,w=e.offsetWidth,h=e.offsetHeight;while(e&&e!==m){x+=e.offsetLeft;y+=e.offsetTop;e=e.offsetParent}return{x,y,w,h}}
// One unbroken path: down the left of one stint, across the gap, down the right of the next.
function draw(){const W=m.clientWidth,H=m.offsetHeight,c=W/2,P=[...m.querySelectorAll('.pic,.ph')].map(box),b=box([...m.querySelectorAll('.lede')].pop()),F=[...m.querySelectorAll('.facts')].map(box),o=W>560?Math.max(-6,Math.min(...P.map(a=>a.x))-60):-12,R=24;
s.setAttribute('width',W);s.setAttribute('height',H);let x=c,d=`M${c} ${from=b.y+b.h+20}`;
P.forEach((n,i)=>{const last=i==P.length-1,to=last?c:i%2?W-o:o,k=to>x?1:-1,mid=i?(F[i-1].y+F[i-1].h+n.y)/2+2:n.y-34;
d+=`V${mid-R}Q${x} ${mid} ${x+k*R} ${mid}H${to-k*R}Q${to} ${mid} ${to} ${mid+R}`;x=to;if(last)d+=`V${n.y+16}`});
p.setAttribute('d',d);L=p.getTotalLength();if(still)return;
// how far down the page each step of the line is, averaged so the tip glides through the bends
const y=[];for(let l=0;l<=L;l+=S)y.push(p.getPointAtLength(l).y);const w=22;Y=y.map((_,i)=>{let a=0,k=0;for(let j=Math.max(0,i-w);j<=Math.min(y.length-1,i+w);j++){a+=y[j];k++}return a/k});
p.style.strokeDasharray=L+' '+(L+99);kick()}
function goal(){const top=m.getBoundingClientRect().top+scrollY,max=document.documentElement.scrollHeight-innerHeight,v=innerHeight*.58,u=Math.min(1,scrollY/420),first=top+from+16,y=scrollY+first+(Math.max(v,first)-first)*u-top;
if(max-scrollY<4)return L;let a=0,b=Y.length-1;while(a<b){const h=a+b>>1;Y[h]<y?a=h+1:b=h}const f=a?(y-Y[a-1])/((Y[a]-Y[a-1])||1):0;let g=Math.max(16,(a-1+Math.min(1,Math.max(0,f)))*S);
const z=Math.max(0,1-(max-scrollY)/260);return Math.min(L,g+(L-g)*z*z)}
function step(){q=0;const g=goal(),e=g-at;at=Math.abs(e)<.5?g:at+e*.16;p.style.strokeDashoffset=L-at;const a=p.getPointAtLength(Math.max(0,at-7)),b=p.getPointAtLength(at);t.setAttribute('transform',`translate(${b.x} ${b.y}) rotate(${Math.atan2(b.y-a.y,b.x-a.x)*57.2958-90})`);
t.classList.toggle('off',at>L-24);if(at!==g)kick()}
function kick(){q||(q=requestAnimationFrame(step))}
addEventListener('scroll',kick,{passive:true});addEventListener('resize',kick);new ResizeObserver(draw).observe(m);document.fonts&&document.fonts.ready.then(draw);draw()})()</script>'''


def render_work(site, work):
    from PIL import Image
    parts = [f'<p class="top"><a class="me" href="/">{html.escape(site["name"])}<span class="dot">.</span></a></p>']
    parts.append("".join(f'<p class="lede">{inline(l)}</p>' for l in work["intro"]))
    for w in work["items"]:
        if w.get("embed"):  # drawn on the page itself instead of a picture
            pic = (ROOT / w["embed"]).read_text(encoding="utf-8").strip()
        elif (ROOT / "static" / w["photo"]).exists():
            pw, ph = Image.open(ROOT / "static" / w["photo"]).size
            tall = " tall" if pw <= ph else ""
            pic = f'<img class="pic{tall}" style="aspect-ratio:{'4/5' if tall else '3/2'}" src="/{w["photo"]}" alt="{html.escape(w["brief"], quote=True)}" width="{pw}" height="{ph}" decoding="async">'
        else:
            pic = f'<div class="ph"><span>Photo needed: {html.escape(w["brief"])}</span></div>'
        facts = "".join(f"<span>{inline(f.strip())}</span>" for f in w["facts"].split("|"))
        parts.append(f'<section>{pic}<h2>{html.escape(w["name"])}</h2><p class="say">{inline(w["text"])}</p><p class="facts">{facts}</p></section>')
    body = '<main class="work">' + "\n".join(parts) + "</main>" + TRACK_JS
    return page(site, f"Work \u00b7 {site['name']}", " ".join(work["intro"]), site["domain"] + "/work/", f"{site['domain']}/og/home.jpg", body)


def render_404(site):
    body = f'<p class="t">Not found</p><div class="body"><p>Nothing here. Even robots take a wrong turn sometimes.</p></div><p class="id"><a href="/">{html.escape(site["name"])}</a></p>'
    return page(site, "Not found", "Not found", site["domain"] + "/404", f"{site['domain']}/og/home.jpg", body)


def render_feed(site, posts):
    items = []
    for p in posts:
        link = f"{site['domain']}/{p['slug']}/"
        content = "".join(f"<p>{x}</p>" for x in p["paras_html"])
        items.append(
            f"<item><title>{html.escape(p['title'])}</title><link>{link}</link><guid>{link}</guid>"
            f"<pubDate>{format_datetime(p['date'])}</pubDate><description>{html.escape(content)}</description></item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
        f"<title>{html.escape(site['name'])}</title><link>{site['domain']}/</link>"
        f"<description>{html.escape(site.get('tagline') or site['name'])}</description>{''.join(items)}</channel></rss>"
    )


# ---------------------------------------------------------------- images

_TTF = {}


def _card_font(name="whysid-sans"):
    """Variable TTF for Pillow, converted once from the site's woff2."""
    if name not in _TTF:
        from fontTools.ttLib import TTFont
        import tempfile
        f = TTFont(FONTS / f"{name}.woff2")
        f.flavor = None
        path = Path(tempfile.gettempdir()) / f"{name}.ttf"
        f.save(path)
        _TTF[name] = str(path)
    return _TTF[name]


def card(site, post, out_path):
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1200, 630
    bg, fg, mute, accent = "#f7f5f0", "#1c1b19", "#6b6761", "#b8401f"
    ttf = _card_font()

    def font(size, weight):
        f = ImageFont.truetype(ttf, size)
        f.set_variation_by_axes([weight])
        return f

    def greedy(d, words, f, width):
        lines, cur = [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if cur and d.textlength(t, font=f) > width:
                lines.append(cur)
                cur = w
            else:
                cur = t
        if cur:
            lines.append(cur)
        return lines

    def wrap(d, text, f, width, max_lines):
        """Balanced wrap: same line count as greedy, but even line lengths."""
        words = text.split()
        n = len(greedy(d, words, f, width))
        lo, hi = 50, width
        while lo < hi:
            mid = (lo + hi) // 2
            if len(greedy(d, words, f, mid)) <= n:
                hi = mid
            else:
                lo = mid + 1
        lines = greedy(d, words, f, lo)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip(".,;:") + "\u2026"
        return lines

    def name_with_dot(d, x, y, size):
        f = font(size, 600)
        d.text((x, y), site["name"], font=f, fill=fg)
        d.text((x + d.textlength(site["name"], font=f), y), ".", font=f, fill=accent)

    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)

    if post is None:  # home card
        name_with_dot(d, 96, 112, 72)
        lines = list(site["intro_lines"])
        y = 112 + 72 * 1.2 + 28
        if lines:
            d.text((96, y), lines[0], font=font(34, 380), fill=fg)
            y += 34 * 1.5 + 22
        for l in lines[1:3]:
            d.text((96, y), l, font=font(26, 380), fill=mute)
            y += 26 * 1.5
        d.text((96, H - 96 - 22), "whysid.com", font=font(22, 380), fill=mute)
    elif post["picture"]:
        pic = Image.open(post["picture"]).convert("RGB")
        pw, ph = 760, 630
        scale = max(pw / pic.width, ph / pic.height)
        pic = pic.resize((round(pic.width * scale), round(pic.height * scale)), Image.LANCZOS)
        left, top = (pic.width - pw) // 2, (pic.height - ph) // 2
        img.paste(pic.crop((left, top, left + pw, top + ph)), (0, 0))
        x, width = 816, 336
        ft, fb = font(40, 600), font(22, 380)
        y = 64
        for line in wrap(d, post["title"], ft, width, 4):
            d.text((x, y), line, font=ft, fill=fg)
            y += 40 * 1.2
        y += 20
        for line in wrap(d, post["first"], fb, width, 5):
            d.text((x, y), line, font=fb, fill=mute)
            y += 22 * 1.5
        name_with_dot(d, x, H - 64 - 22, 22)
    else:
        ft, fb = font(64, 600), font(30, 380)
        y = 104
        for line in wrap(d, post["title"], ft, 1000, 3):
            d.text((96, y), line, font=ft, fill=fg)
            y += 64 * 1.15
        y += 28
        for line in wrap(d, post["first"], fb, 960, 3):
            d.text((96, y), line, font=fb, fill=mute)
            y += 30 * 1.45
        name_with_dot(d, 96, H - 96 - 26, 26)
        date = f"{post['date']:%d %b %y}"
        fd = font(22, 380)
        d.text((W - 96 - d.textlength(date, font=fd), H - 96 - 22), date, font=fd, fill=mute)

    img.save(out_path, "JPEG", quality=88, optimize=True)


def square(site, post, out_path):
    """The post page as a square picture, for sharing next to the link."""
    from PIL import Image, ImageDraw, ImageFont

    S, M = 1200, 88
    W = S - 2 * M
    bg, fg, mute, line_c, accent = "#f7f5f0", "#1c1b19", "#6b6761", "#cbc6bd", "#b8401f"
    img = Image.new("RGB", (S, S), bg)
    d = ImageDraw.Draw(img)

    def font(size, weight, name="whysid-sans"):
        f = ImageFont.truetype(_card_font(name), size)
        if weight:  # the mono has a single weight
            f.set_variation_by_axes([weight])
        return f

    def words(para):
        """[[(text, bold, link), ...], ...]: one list of styled pieces per word."""
        out, bold, link, glue = [], False, False, False
        for tok in re.split(r"(<[^>]+>)", para):
            if tok.startswith("<"):
                if "strong" in tok:
                    bold = tok[1] != "/"
                elif tok[:2] == "<a" or tok == "</a>":
                    link = tok[1] != "/"
                continue
            for bit in re.findall(r"\s+|\S+", html.unescape(tok)):
                if bit.isspace():
                    glue = False
                elif glue:
                    out[-1].append((bit, bold, link))
                else:
                    out.append([(bit, bold, link)])
                    glue = True
        return out

    def layout(size):
        reg, bold = font(size, 380), font(size, 600)
        space = d.textlength(" ", font=reg)
        paras = []
        for para in post["paras_html"]:
            lines, x = [[]], 0
            for w in words(para):
                ww = sum(d.textlength(t, font=bold if b else reg) for t, b, _ in w)
                if lines[-1] and x + ww > W:
                    lines.append([])
                    x = 0
                lines[-1].append((x, w))
                x += ww + space
            paras.append(lines)
        rows = sum(len(p) for p in paras)
        return paras, rows * size * 1.5 + (len(paras) - 1) * size * 0.8, reg, bold, space

    def title_lines(f):
        lines, cur = [], ""
        for w in post["title"].split():
            t = (cur + " " + w).strip()
            if cur and d.textlength(t, font=f) > W:
                lines.append(cur)
                cur = w
            else:
                cur = t
        return lines + [cur]

    # his name, as at the top of the page, with the address opposite
    f = font(30, 600)
    base = M + 24
    d.text((M, base), site["name"], font=f, fill=fg, anchor="ls")
    d.text((M + d.textlength(site["name"], font=f), base), ".", font=f, fill=accent, anchor="ls")
    d.text((S - M, base), site["domain"].split("//")[-1], font=font(28, 380), fill=mute, anchor="rs")

    ft = font(54, 600)
    titles = title_lines(ft)
    head = 28 + 20 + len(titles) * 54 * 1.2 + 32
    room = S - M - (base + 64) - head

    # the largest text that fits; a picture gets at least 45% of the room
    text_room = room * 0.5 if post["picture"] else room
    for size in range(42, 27, -1):
        paras, tall, reg, bold, space = layout(size)
        if tall <= text_room:
            break

    y = base + 64
    if post["picture"]:
        pic = Image.open(post["picture"]).convert("RGB")
        pw, ph = W, int(room - min(tall, text_room) - 40)
        k = max(pw / pic.width, ph / pic.height)
        pic = pic.resize((round(pic.width * k), round(pic.height * k)), Image.LANCZOS)
        left, top = (pic.width - pw) // 2, (pic.height - ph) // 2
        img.paste(pic.crop((left, top, left + pw, top + ph)), (M, int(y)))
        y += ph + 40

    x, fm = M, font(26, None, "whysid-mono")
    for part in f"{post['date']:%d %b %y}".split():
        d.text((x, y), part, font=fm, fill=mute, anchor="lt")
        x += d.textlength(part, font=fm) + 9
    y += 28 + 20
    for t in titles:
        d.text((M, y + 54), t, font=ft, fill=fg, anchor="ls")
        y += 54 * 1.2
    y += 32

    end = S - M
    for lines in paras:
        for i, line in enumerate(lines):
            by = y + size * 1.05
            last = y + size * 1.5 * 2 > end + size * 0.5 and not (lines is paras[-1] and i == len(lines) - 1)
            for lx, w in line:
                cx = M + lx
                for t, b, link in w:
                    f = bold if b else reg
                    n = d.textlength(t, font=f)
                    if link:
                        gap = 0 if w is line[-1][1] else space
                        d.line((cx, by + 9, cx + n + gap, by + 9), fill=line_c, width=3)
                    d.text((cx, by), t, font=f, fill=fg, anchor="ls")
                    cx += n
            y += size * 1.5
            if last:  # a post too long for the square stops here; the link has the rest
                d.text((cx, by), " \u2026", font=reg, fill=fg, anchor="ls")
                break
        else:
            y += size * 0.8
            continue
        break

    if not post["picture"]:
        # a smaller file; "max coverage" keeps the small red dot, which the default method turns grey
        img = img.quantize(128, method=Image.Quantize.MAXCOVERAGE, dither=Image.Dither.NONE)
    img.save(out_path, "PNG", optimize=True)


def picture(post, out_path):
    from PIL import Image

    pic = Image.open(post["picture"]).convert("RGB")
    W, H = 1200, 900
    scale = max(W / pic.width, H / pic.height)
    pic = pic.resize((round(pic.width * scale), round(pic.height * scale)), Image.LANCZOS)
    left, top = (pic.width - W) // 2, (pic.height - H) // 2
    pic.crop((left, top, left + W, top + H)).save(out_path, "JPEG", quality=80, optimize=True, progressive=True)


# ---------------------------------------------------------------- main

def main():
    site = load_site()
    posts = load_posts()
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "fonts").mkdir(parents=True)
    (OUT / "og").mkdir()
    shutil.copy(FONTS / "whysid-sans.woff2", OUT / "fonts" / "a.woff2")
    shutil.copy(FONTS / "whysid-mono.woff2", OUT / "fonts" / "m.woff2")
    for f in (ROOT / "static").iterdir():
        shutil.copy(f, OUT / f.name)

    (OUT / "index.html").write_text(render_home(site, posts), encoding="utf-8")
    work = load_work()
    if work:
        (OUT / "work").mkdir()
        (OUT / "work" / "index.html").write_text(render_work(site, work), encoding="utf-8")
    (OUT / "404.html").write_text(render_404(site), encoding="utf-8")
    (OUT / "feed.xml").write_text(render_feed(site, posts), encoding="utf-8")
    (OUT / "_headers").write_text("/fonts/*\n  Cache-Control: public, max-age=31536000, immutable\n/og/*\n  Cache-Control: public, max-age=86400\n", encoding="utf-8")
    card(site, None, OUT / "og" / "home.jpg")

    for i, p in enumerate(posts):
        # next older post; the oldest loops back to the newest
        following = posts[(i + 1) % len(posts)] if len(posts) > 1 else None
        d = OUT / p["slug"]
        d.mkdir()
        (d / "index.html").write_text(render_post(site, p, following), encoding="utf-8")
        if p["picture"]:
            picture(p, d / "picture.jpg")
        card(site, p, OUT / "og" / f"{p['slug']}.jpg")
        square(site, p, OUT / "og" / f"{p['slug']}-square.png")
        size = sum(f.stat().st_size for f in d.iterdir()) + (OUT / "fonts" / "a.woff2").stat().st_size
        flag = "  (over 300 KB)" if size > 300_000 else ""
        print(f"/{p['slug']}/  {p['words']} words  {size // 1024} KB{flag}")
    print(f"home + {len(posts)} posts built into {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
