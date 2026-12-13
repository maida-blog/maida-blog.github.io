#!/usr/bin/env python3
"""Publish due drafts from _drafts/ into the site.

A draft is due when its frontmatter says status: ready and its date is today
or earlier in Africa/Casablanca. The page is stamped with the day it actually
went live, never the queued date. Any error exits non-zero so the workflow
fails loudly and nothing is committed.
"""
import datetime, json, os, re, shutil, sys, zoneinfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRAFTS = os.path.join(ROOT, "_drafts")  # overridden by --drafts-dir
DONE = os.path.join(ROOT, "_published")  # kept inside the queue checkout
TEMPLATE = os.path.join(ROOT, "_templates", "article.html")
SITE = "https://maida-blog.github.io"
TZ = zoneinfo.ZoneInfo("Africa/Casablanca")
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو",
          "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def parse(path):
    raw = open(path, encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if not m:
        raise SystemExit("bad frontmatter: %s" % path)
    meta = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    return meta, m.group(2).strip()


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def build(meta, body, live):
    tpl = open(TEMPLATE, encoding="utf-8").read()
    day = live.strftime("%Y-%m-%d")
    daytxt = "%d %s %d" % (live.day, MONTHS[live.month - 1], live.year)
    slug = meta["slug"]
    minutes = meta.get("minutes", "5")
    main = """<section class="art">
  <div class="wrap narrow">
    <nav class="crumb" aria-label="مسار التصفح"><a href="index.html">الرئيسية</a> / <a href="%s">%s</a></nav>
    <header class="art-head">
      <p class="kicker">%s</p>
      <h1>%s</h1>
      <p class="dek">%s</p>
      <div class="art-meta">
        <a href="author.html" rel="author">بنال</a><span class="dot"></span>
        <time datetime="%s">%s</time><span class="dot"></span>
        <span>قراءة في %s دقائق</span>
      </div>
    </header>
%s
  </div>
</section>""" % (meta.get("category_url", "articles.html"), esc(meta.get("category", "مقالات")),
                 esc(meta.get("category", "مقالات")), esc(meta["title"]), esc(meta.get("dek", "")),
                 day, daytxt, minutes, body)
    ld = {"@context": "https://schema.org", "@type": "Article",
          "headline": meta["title"], "description": meta.get("dek", ""),
          "datePublished": day, "dateModified": day, "inLanguage": "ar",
          "image": [SITE + "/" + meta.get("ogimage", "assets/og-default.png")],
          "author": {"@type": "Person", "name": "بنال", "url": SITE + "/author.html"},
          "publisher": {"@type": "Organization", "name": "مائدة", "url": SITE},
          "mainEntityOfPage": {"@type": "WebPage", "@id": "%s/%s.html" % (SITE, slug)},
          "about": {"@type": "Thing", "name": meta.get("category", "")}}
    out = (tpl.replace("{{TITLE}}", esc(meta["title"]))
              .replace("{{DEK}}", esc(meta.get("dek", "")))
              .replace("{{SLUG}}", slug)
              .replace("{{OGIMAGE}}", meta.get("ogimage", "assets/og-default.png"))
              .replace("{{JSONLD}}", '<script type="application/ld+json">%s</script>'
                       % json.dumps(ld, ensure_ascii=False))
              .replace("{{MAIN}}", main))
    return out, day, daytxt


def update_sitemap(slug, day):
    p = os.path.join(ROOT, "sitemap.xml")
    s = open(p, encoding="utf-8").read()
    loc = "%s/%s.html" % (SITE, slug)
    if loc in s:
        return
    entry = '  <url><loc>%s</loc><lastmod>%s</lastmod><priority>0.8</priority></url>\n</urlset>' % (loc, day)
    open(p, "w", encoding="utf-8").write(s.replace("</urlset>", entry))


def update_feed(meta, slug, day):
    p = os.path.join(ROOT, "feed.xml")
    if not os.path.exists(p):
        return
    s = open(p, encoding="utf-8").read()
    link = "%s/%s.html" % (SITE, slug)
    if link in s:
        return
    item = ('    <item><title>%s</title><link>%s</link><guid>%s</guid>'
            '<pubDate>%s</pubDate><description>%s</description></item>\n'
            % (esc(meta["title"]), link, link,
               live_rfc(day), esc(meta.get("dek", ""))))
    i = s.find("<item>")
    s = s[:i] + item + s[i:] if i > -1 else s.replace("</channel>", item + "</channel>")
    open(p, "w", encoding="utf-8").write(s)


def live_rfc(day):
    d = datetime.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
    return d.strftime("%a, %d %b %Y 06:00:00 +0000")


def update_home(meta, slug, day, daytxt):
    p = os.path.join(ROOT, "index.html")
    s = open(p, encoding="utf-8").read()
    if '"%s.html"' % slug in s:
        return
    card = ('<li class="acard"><a href="%s.html">\n  <img src="%s" alt="%s" width="900" height="675" loading="lazy" decoding="async">\n'
            '  <div class="abody"><span class="achip">%s</span><h3>%s</h3><span class="ameta"><time datetime="%s">%s</time></span></div>\n</a></li>'
            % (slug, meta.get("image", "assets/og-default.png"), esc(meta["title"]),
               esc(meta.get("category", "")), esc(meta["title"]), day, daytxt))
    s = s.replace('<ul class="agrid">', '<ul class="agrid">' + card, 1)
    skip = {"index.html", "404.html", "about.html", "contact.html", "privacy.html",
            "author.html", "articles.html"}
    total = len([f for f in os.listdir(ROOT) if f.endswith(".html") and f not in skip
                 and not f.startswith(("category-", "recipe", "recipes"))])
    s = re.sub(r'<span class="count">[^<]*</span>', '<span class="count">%d مقالاً</span>' % total, s, count=1)
    open(p, "w", encoding="utf-8").write(s)


def main():
    today = datetime.datetime.now(TZ).date()
    force = "--force" in sys.argv
    only = None
    for a in sys.argv:
        if a.startswith("--slug="):
            only = a.split("=", 1)[1]
    global DRAFTS, DONE
    for a in sys.argv:
        if a.startswith("--drafts-dir="):
            DRAFTS = os.path.abspath(a.split("=", 1)[1])
            DONE = os.path.join(os.path.dirname(DRAFTS), "_published")
    os.makedirs(DONE, exist_ok=True)
    published = []
    for name in sorted(os.listdir(DRAFTS)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(DRAFTS, name)
        if name.lower() in ("readme.md", "index.md"):
            continue
        meta, body = parse(path)
        if only and meta.get("slug") != only:
            continue
        if meta.get("status", "draft") != "ready":
            continue
        queued = datetime.date.fromisoformat(meta["date"])
        slot = meta.get("time", "").strip()
        now = datetime.datetime.now(TZ)
        if slot and re.match(r"^\d{2}:\d{2}$", slot):
            hh, mm = int(slot[:2]), int(slot[3:])
            due_at = datetime.datetime.combine(queued, datetime.time(hh, mm), tzinfo=TZ)
        else:
            due_at = datetime.datetime.combine(queued, datetime.time(5, 30), tzinfo=TZ)
        if due_at > now and not force:
            continue
        if len(body) < 800:
            raise SystemExit("refusing to publish %s: body too short (%d chars)" % (name, len(body)))
        live = today
        page, day, daytxt = build(meta, body, live)
        open(os.path.join(ROOT, meta["slug"] + ".html"), "w", encoding="utf-8").write(page)
        update_sitemap(meta["slug"], day)
        update_feed(meta, meta["slug"], day)
        update_home(meta, meta["slug"], day, daytxt)
        shutil.move(path, os.path.join(DONE, name))
        published.append((meta["slug"], day))
    print(json.dumps({"published": published}, ensure_ascii=False))


if __name__ == "__main__":
    main()
