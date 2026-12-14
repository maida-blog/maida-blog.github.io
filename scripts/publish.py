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




ART_EXCLUDE = {"index.html", "404.html", "about.html", "contact.html", "privacy.html",
               "author.html", "articles.html"}


def article_list():
    """Every published article page, newest first."""
    out = []
    for f in sorted(os.listdir(ROOT)):
        if not f.endswith(".html") or f in ART_EXCLUDE:
            continue
        if f.startswith(("category-", "recipe", "articles-")):
            continue
        h = open(os.path.join(ROOT, f), encoding="utf-8").read()
        t = re.search(r"<h1>(.*?)</h1>", h, re.S)
        d = re.search(r'<p class="dek">(.*?)</p>', h, re.S)
        c = re.search(r'<p class="kicker">(.*?)</p>', h, re.S)
        dt = re.search(r'<time datetime="([^"]+)"', h)
        if not t:
            continue
        img = re.search(r'<img class="art-banner"[^>]*src="([^"]+)"', h)
        out.append({"img": img.group(1) if img else "", "file": f, "title": t.group(1).strip(),
                    "dek": d.group(1).strip() if d else "",
                    "cat": c.group(1).strip() if c else "",
                    "date": dt.group(1) if dt else ""})
    out.sort(key=lambda a: (a["date"], a["file"]), reverse=True)
    return out


def rebuild_articles(per_page=40):
    """Regenerate /articles.html (and its pages) from the articles on disk."""
    base_path = os.path.join(ROOT, "articles.html")
    if not os.path.exists(base_path):
        return
    base = open(base_path, encoding="utf-8").read()
    arts = article_list()
    chunks = [arts[i:i + per_page] for i in range(0, len(arts), per_page)] or [[]]
    for idx, chunk in enumerate(chunks, 1):
        rows = "\n".join(
            '<li class="row"><a href="%s">\n  <span class="r-main"><span class="achip">%s</span>'
            '<span class="r-title">%s</span><span class="r-dek">%s</span></span>\n'
            '  <span class="r-meta">%s</span>\n</a></li>'
            % (a["file"], a["cat"], a["title"], a["dek"], a["date"]) for a in chunk)
        nav = []
        if idx > 1:
            prev = "articles.html" if idx == 2 else "articles-%d.html" % (idx - 1)
            nav.append('<a class="pager-prev" href="%s">الصفحة السابقة</a>' % prev)
        if idx < len(chunks):
            nav.append('<a class="pager-next" href="articles-%d.html">الصفحة التالية</a>' % (idx + 1))
        pager = '<nav class="pager">%s</nav>' % "".join(nav) if nav else ""
        page = base
        page = re.sub(r'<ul class="rows">.*?</ul>', '<ul class="rows">%s</ul>' % rows, page, count=1, flags=re.S)
        page = re.sub(r'<span class="count">[^<]*</span>',
                      '<span class="count">%d مقالاً</span>' % len(arts), page, count=1)
        page = page.replace('</section>', pager + '\n</section>', 1)
        name = "articles.html" if idx == 1 else "articles-%d.html" % idx
        open(os.path.join(ROOT, name), "w", encoding="utf-8").write(page)


def rebuild_home_grid(latest=12):
    """Keep the home page grid to the newest few and send the rest to /articles.html."""
    p = os.path.join(ROOT, "index.html")
    s = open(p, encoding="utf-8").read()
    hero = re.search(r'<a class="lead-main" href="([^"]+)"', s)
    hero_file = hero.group(1) if hero else None
    arts = [a for a in article_list() if a["file"] != hero_file][:latest]
    cards = "\n".join(
        '<li class="acard"><a href="%s">\n  %s\n  <div class="abody"><span class="achip">%s</span>'
        '<h3>%s</h3><span class="ameta"><time datetime="%s">%s</time></span></div>\n</a></li>'
        % (a["file"],
           '<img src="%s" alt="%s" width="900" height="675" loading="lazy" decoding="async">' % (a["img"], a["title"]) if a["img"] else "",
           a["cat"], a["title"], a["date"], a["date"]) for a in arts)
    s = re.sub(r'<ul class="agrid">.*?</ul>', '<ul class="agrid">%s</ul>' % cards, s, count=1, flags=re.S)
    s = re.sub(r'<span class="count">[^<]*</span>',
               '<span class="count">%d مقالاً</span>' % len(article_list()), s, count=1)
    open(p, "w", encoding="utf-8").write(s)


def cap_feed(limit=50):
    p = os.path.join(ROOT, "feed.xml")
    if not os.path.exists(p):
        return
    s = open(p, encoding="utf-8").read()
    items = re.findall(r"<item>.*?</item>", s, re.S)
    if len(items) <= limit:
        return
    head = s.split("<item>")[0]
    tail = s.rsplit("</item>", 1)[1]
    open(p, "w", encoding="utf-8").write(head + "".join(items[:limit]) + tail)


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
    if published:
        rebuild_articles()
        rebuild_home_grid()
        cap_feed()
    print(json.dumps({"published": published}, ensure_ascii=False))


if __name__ == "__main__":
    main()
