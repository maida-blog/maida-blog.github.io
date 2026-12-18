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
RECIPE_TEMPLATE = os.path.join(ROOT, "_templates", "recipe.html")


def _site_root():
    """The checkout the pages are written into.

    The script lives on the queue branch, which the workflow checks out under
    queue/, so the script's own directory is not the site. Prefer --site-root,
    then a current directory that looks like the site, then the parent of the
    queue checkout.
    """
    for a in sys.argv:
        if a.startswith("--site-root="):
            return os.path.abspath(a.split("=", 1)[1])
    cwd = os.getcwd()
    if os.path.exists(os.path.join(cwd, "index.html")):
        return cwd
    up = os.path.dirname(ROOT)
    if os.path.exists(os.path.join(up, "index.html")):
        return up
    return ROOT


SITE_ROOT = _site_root()
SITE = "https://maida-92b.pages.dev"


def u(path):
    """Public URL for a page file: /slug, never /slug.html (the site serves clean URLs)."""
    if path in ("index.html", ""):
        return SITE + "/"
    return SITE + "/" + path[:-5] if path.endswith(".html") else SITE + "/" + path
# Morocco runs on UTC+1 all year except Ramadan (when it drops to UTC+0).
# Pinned as a fixed offset on purpose: the GitHub runner's tz database resolved
# Africa/Casablanca to UTC+0 and silently held every slot back an hour.
TZ = datetime.timezone(datetime.timedelta(hours=1), "Africa/Casablanca")
EARLY_MINUTES = 15  # publish a slot at most this many minutes before its time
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


def clean_links(html):
    """Drafts sometimes carry .html links; the site serves clean URLs, so strip them."""
    return re.sub(r'href="([a-z0-9\-]+)\.html"', r'href="\1"', html)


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
    <nav class="crumb" aria-label="مسار التصفح"><a href="./">الرئيسية</a> / <a href="%s">%s</a></nav>
    <header class="art-head">
      <p class="kicker">%s</p>
      <h1>%s</h1>
      <p class="dek">%s</p>
      <div class="art-meta">
        <a href="author" rel="author">بنال</a><span class="dot"></span>
        <time datetime="%s">%s</time><span class="dot"></span>
        <span>قراءة في %s دقائق</span>
      </div>
    </header>
%s
  </div>
</section>""" % (meta.get("category_url", "articles").removesuffix(".html"), esc(meta.get("category", "مقالات")),
                 esc(meta.get("category", "مقالات")), esc(meta["title"]), esc(meta.get("dek", "")),
                 day, daytxt, minutes, clean_links(body))
    ld = {"@context": "https://schema.org", "@type": "Article",
          "headline": meta["title"], "description": meta.get("dek", ""),
          "datePublished": day, "dateModified": day, "inLanguage": "ar",
          "image": [SITE + "/" + meta.get("ogimage", "assets/og-default.png")],
          "author": {"@type": "Person", "name": "بنال", "url": u("author.html")},
          "publisher": {"@type": "Organization", "name": "مائدة", "url": SITE},
          "mainEntityOfPage": {"@type": "WebPage", "@id": u(slug + ".html")},
          "about": {"@type": "Thing", "name": meta.get("category", "")}}
    out = (tpl.replace("{{TITLE}}", esc(meta["title"]))
              .replace("{{DEK}}", esc(meta.get("dek", "")))
              .replace("{{SLUG}}", slug)
              .replace("{{OGIMAGE}}", meta.get("ogimage", "assets/og-default.png"))
              .replace("{{JSONLD}}", '<script type="application/ld+json">%s</script>'
                       % json.dumps(ld, ensure_ascii=False))
              .replace("{{MAIN}}", main))
    return out, day, daytxt


def update_sitemap(slug, day, priority="0.8"):
    p = os.path.join(SITE_ROOT, "sitemap.xml")
    s = open(p, encoding="utf-8").read()
    loc = u(slug + ".html")
    if loc in s:
        return
    entry = '  <url><loc>%s</loc><lastmod>%s</lastmod><priority>%s</priority></url>\n</urlset>' % (loc, day, priority)
    open(p, "w", encoding="utf-8").write(s.replace("</urlset>", entry))


def update_feed(meta, slug, day):
    p = os.path.join(SITE_ROOT, "feed.xml")
    if not os.path.exists(p):
        return
    s = open(p, encoding="utf-8").read()
    link = u(slug + ".html")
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
    p = os.path.join(SITE_ROOT, "index.html")
    s = open(p, encoding="utf-8").read()
    if 'href="%s"' % slug in s:
        return
    card = ('<li class="acard"><a href="%s">\n  <img src="%s" alt="%s" width="900" height="675" loading="lazy" decoding="async">\n'
            '  <div class="abody"><span class="achip">%s</span><h3>%s</h3><span class="ameta"><time datetime="%s">%s</time></span></div>\n</a></li>'
            % (slug, meta.get("image", "assets/og-default.png"), esc(meta["title"]),
               esc(meta.get("category", "")), esc(meta["title"]), day, daytxt))
    s = s.replace('<ul class="agrid">', '<ul class="agrid">' + card, 1)
    skip = {"index.html", "404.html", "about.html", "contact.html", "privacy.html",
            "author.html", "articles.html"}
    total = len([f for f in os.listdir(SITE_ROOT) if f.endswith(".html") and f not in skip
                 and not f.startswith(("category-", "recipe", "recipes"))])
    s = re.sub(r'<span class="count">[^<]*</span>', '<span class="count">%d مقالاً</span>' % total, s, count=1)
    open(p, "w", encoding="utf-8").write(s)




ART_EXCLUDE = {"index.html", "404.html", "about.html", "contact.html", "privacy.html",
               "author.html", "articles.html"}


def article_list():
    """Every published article page, newest first."""
    out = []
    for f in sorted(os.listdir(SITE_ROOT)):
        if not f.endswith(".html") or f in ART_EXCLUDE:
            continue
        if f.startswith(("category-", "recipe", "articles-")):
            continue
        h = open(os.path.join(SITE_ROOT, f), encoding="utf-8").read()
        t = re.search(r"<h1>(.*?)</h1>", h, re.S)
        d = re.search(r'<p class="dek">(.*?)</p>', h, re.S)
        c = re.search(r'<p class="kicker">(.*?)</p>', h, re.S)
        dt = re.search(r'<time datetime="([^"]+)"', h)
        if not t:
            continue
        img = re.search(r'<img class="art-banner"[^>]*src="([^"]+)"', h)
        out.append({"img": img.group(1) if img else "", "file": f[:-5], "title": t.group(1).strip(),
                    "dek": d.group(1).strip() if d else "",
                    "cat": c.group(1).strip() if c else "",
                    "date": dt.group(1) if dt else ""})
    out.sort(key=lambda a: (a["date"], a["file"]), reverse=True)
    return out


def rebuild_articles(per_page=40):
    """Regenerate /articles.html (and its pages) from the articles on disk."""
    base_path = os.path.join(SITE_ROOT, "articles.html")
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
            prev = "articles" if idx == 2 else "articles-%d" % (idx - 1)
            nav.append('<a class="pager-prev" href="%s">الصفحة السابقة</a>' % prev)
        if idx < len(chunks):
            nav.append('<a class="pager-next" href="articles-%d">الصفحة التالية</a>' % (idx + 1))
        pager = '<nav class="pager">%s</nav>' % "".join(nav) if nav else ""
        page = base
        page = re.sub(r'<ul class="rows">.*?</ul>', '<ul class="rows">%s</ul>' % rows, page, count=1, flags=re.S)
        page = re.sub(r'<span class="count">[^<]*</span>',
                      '<span class="count">%d مقالاً</span>' % len(arts), page, count=1)
        page = page.replace('</section>', pager + '\n</section>', 1)
        name = "articles.html" if idx == 1 else "articles-%d.html" % idx
        open(os.path.join(SITE_ROOT, name), "w", encoding="utf-8").write(page)


def _daytxt(iso):
    try:
        d = datetime.date.fromisoformat(iso)
    except Exception:
        return iso
    return "%d %s %d" % (d.day, MONTHS[d.month - 1], d.year)


def rebuild_home_grid(latest=12):
    """Keep the home page grid to the newest few and send the rest to /articles.html."""
    p = os.path.join(SITE_ROOT, "index.html")
    s = open(p, encoding="utf-8").read()
    hero = re.search(r'<a class="lead-main" href="([^"]+)"', s)
    hero_file = hero.group(1) if hero else None
    arts = [a for a in article_list() if a["file"] != hero_file][:latest]
    cards = "\n".join(
        '<li class="acard"><a href="%s">\n  %s\n  <div class="abody"><span class="achip">%s</span>'
        '<h3>%s</h3><span class="ameta"><time datetime="%s">%s</time></span></div>\n</a></li>'
        % (a["file"],
           '<img src="%s" alt="%s" width="900" height="675" loading="lazy" decoding="async">' % (a["img"], a["title"]) if a["img"] else "",
           a["cat"], a["title"], a["date"], _daytxt(a["date"])) for a in arts)
    s = re.sub(r'<ul class="agrid">.*?</ul>', '<ul class="agrid">%s</ul>' % cards, s, count=1, flags=re.S)
    s = re.sub(r'<span class="count">[^<]*</span>',
               '<span class="count">%d مقالاً</span>' % len(article_list()), s, count=1)
    open(p, "w", encoding="utf-8").write(s)


def cap_feed(limit=50):
    p = os.path.join(SITE_ROOT, "feed.xml")
    if not os.path.exists(p):
        return
    s = open(p, encoding="utf-8").read()
    items = re.findall(r"<item>.*?</item>", s, re.S)
    if len(items) <= limit:
        return
    head = s.split("<item>")[0]
    tail = s.rsplit("</item>", 1)[1]
    open(p, "w", encoding="utf-8").write(head + "".join(items[:limit]) + tail)


# ---------------------------------------------------------------- recipes ---
# A recipe draft carries type: recipe and publishes into the recipes section:
# its own page, a card in the recipes index and in its meal category page, a
# card in the home strip, a sitemap entry and a feed item. The surfaces are
# regenerated from the recipe pages on disk, so they stay right whatever order
# things publish in.

AR_SPELLED = {1: "وصفة واحدة", 2: "وصفتان", 3: "ثلاث", 4: "أربع", 5: "خمس",
              6: "ست", 7: "سبع", 8: "ثمان", 9: "تسع", 10: "عشر",
              11: "إحدى عشرة", 12: "اثنتا عشرة", 13: "ثلاث عشرة", 14: "أربع عشرة",
              15: "خمس عشرة", 16: "ست عشرة", 17: "سبع عشرة", 18: "ثماني عشرة",
              19: "تسع عشرة", 20: "عشرون"}


def ar_total(n):
    """«إحدى عشرة وصفة» — a spelled count for the section intro."""
    if n <= 0:
        return "لا وصفات"
    if n == 1:
        return "وصفة واحدة"
    if n == 2:
        return "وصفتان"
    if n <= 20:
        return "%s وصفة" % AR_SPELLED[n]
    return "%d وصفة" % n


def ar_count(n):
    """«وصفتان» / «9 وصفات» / «12 وصفة» — a count label for a section head."""
    if n <= 0:
        return "لا وصفات"
    if n == 1:
        return "وصفة واحدة"
    if n == 2:
        return "وصفتان"
    if 3 <= n <= 10:
        return "%d وصفات" % n
    return "%d وصفة" % n


def _text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


def recipe_list():
    """Every recipe page on the site, newest first."""
    out = []
    for f in sorted(os.listdir(SITE_ROOT)):
        if not f.startswith("recipe-") or not f.endswith(".html"):
            continue
        h = open(os.path.join(SITE_ROOT, f), encoding="utf-8").read()
        t = re.search(r"<h1>(.*?)</h1>", h, re.S)
        if not t:
            continue
        kick = re.search(r'<p class="kicker">(.*?)</p>', h, re.S)
        parts = [p.strip() for p in _text(kick.group(1) if kick else "").split("·")]
        meal = parts[1] if len(parts) > 1 else ""
        cuisine = parts[2] if len(parts) > 2 else ""
        dek = re.search(r'<p class="dek">(.*?)</p>', h, re.S)
        img = re.search(r'<img class="rphoto"[^>]*src="([^"]+)"', h)
        dt = re.search(r'<meta name="maida-published" content="([^"]+)"', h)
        meta_div = re.search(r'<div class="art-meta">(.*?)</div>', h, re.S)
        spans = re.findall(r"<span>([^<]+)</span>", meta_div.group(1)) if meta_div else []
        prep = spans[0] if spans else ""
        cook = spans[1] if len(spans) > 1 else ""
        serv = spans[2] if len(spans) > 2 else ""
        pm, cm = re.search(r"(\d+)", prep), re.search(r"(\d+)", cook)
        total = (int(pm.group(1)) if pm else 0) + (int(cm.group(1)) if cm else 0)
        lighter = ""
        m = re.search(r"<h2>لماذا هي أخف</h2>\s*<ul><li>(.*?)</li>", h, re.S)
        if m:
            lighter = _text(m.group(1))
        out.append({"file": f[:-5], "slug": f[len("recipe-"):-5], "title": _text(t.group(1)),
                    "dek": _text(dek.group(1)) if dek else "",
                    "img": img.group(1) if img else "", "meal": meal, "cuisine": cuisine,
                    "minutes": total, "serves": serv, "lighter": lighter,
                    "date": dt.group(1) if dt else ""})
    out.sort(key=lambda r: r["file"])
    out.sort(key=lambda r: r["date"], reverse=True)
    return out


def _alt(rec, limit=90):
    a = rec["title"] if not rec["dek"] else "%s — %s" % (rec["title"], rec["dek"])
    return esc(a[:limit])


def recipe_card(rec, strip=False):
    meta = '<span class="rcuisine">%s</span><span>%s دقيقة</span>' % (esc(rec["cuisine"]), rec["minutes"])
    if not strip:
        meta += "<span>%s</span>" % esc(rec["serves"].replace(" أشخاص", ""))
        lighter = ('\n    <p class="rlighter">%s…</p>' % esc(rec["lighter"][:110])) if rec["lighter"] else ""
    else:
        lighter = ""
    return ('<li><article class="rcard"><a href="%s">\n'
            '  <img class="rimg" src="%s" alt="%s" width="900" height="675" loading="lazy" decoding="async">\n'
            '  <div class="rbody">\n    <h3>%s</h3>\n    <p class="rmeta2">%s</p>%s\n  </div>\n'
            '</a></article></li>' % (rec["file"], rec["img"], _alt(rec), esc(rec["title"]), meta, lighter))


def _fill_section(page, section, cards, count):
    """Replace one <div class="sec-head">…</div><ul class="rgrid">…</ul> block."""
    pat = re.compile(r'(<div class="sec-head"><h2>%s</h2><span class="count">)[^<]*(</span></div>\s*<ul class="rgrid">).*?(</ul>)'
                     % re.escape(section), re.S)
    new, n = pat.subn(lambda m: m.group(1) + ar_count(count) + m.group(2) + cards + m.group(3), page, count=1)
    return new, n


def rebuild_recipes_index():
    """Regenerate the recipe cards and counts on /recipes.html."""
    path = os.path.join(SITE_ROOT, "recipes.html")
    if not os.path.exists(path):
        return
    s = open(path, encoding="utf-8").read()
    recs = recipe_list()
    savoury = [r for r in recs if r["meal"] != "حلويات"]
    sweet = [r for r in recs if r["meal"] == "حلويات"]
    for name, group in (("أطباق مالحة", savoury), ("حلويات خفيفة", sweet)):
        s, _ = _fill_section(s, name, "\n".join(recipe_card(r) for r in group), len(group))
    s = re.sub(r'(<h1>وصفات صحية</h1>\s*<p class="dek">)[^<]*(</p>)',
               lambda m: m.group(1) + "%s من مطابخ مختلفة، بنفس طعم البيت وملح وسكر ودهن أقل. كل وصفة بمقادير بالمكيال البيتي، وخطوات مرقمة، وملاحظة تشرح ما يجعلها أخف." % ar_total(len(recs)) + m.group(2),
               s, count=1)
    open(path, "w", encoding="utf-8").write(s)


def rebuild_recipe_categories():
    """Regenerate the two recipe category pages."""
    recs = recipe_list()
    sav = os.path.join(SITE_ROOT, "recipes-savoury.html")
    if os.path.exists(sav):
        s = open(sav, encoding="utf-8").read()
        for meal in ("فطور", "غدا", "عشا"):
            group = [r for r in recs if r["meal"] == meal]
            s, _ = _fill_section(s, meal, "\n".join(recipe_card(r) for r in group), len(group))
        n_sav = len([r for r in recs if r["meal"] != "حلويات"])
        s = re.sub(r'(<h1>أطباق مالحة</h1>\s*<p class="dek">)[^<]*(</p>)',
                   lambda m: m.group(1) + "%s مالحة للفطور والغداء والعشاء: مغربية وشامية ومتوسطية ودولية، بملح ودهن أقل وطعم البيت نفسه." % ar_total(n_sav) + m.group(2),
                   s, count=1)
        open(sav, "w", encoding="utf-8").write(s)
    swt = os.path.join(SITE_ROOT, "recipes-sweet.html")
    if os.path.exists(swt):
        s = open(swt, encoding="utf-8").read()
        group = [r for r in recs if r["meal"] == "حلويات"]
        s, _ = _fill_section(s, "حلويات خفيفة", "\n".join(recipe_card(r) for r in group), len(group))
        s = re.sub(r'(<h1>حلويات خفيفة</h1>\s*<p class="dek">)[^<]*(</p>)',
                   lambda m: m.group(1) + "%s خفيفة بسكر أقل: حلويات البيت نفسها بمقادير أوضح وحصة معروفة." % ar_total(len(group)) + m.group(2),
                   s, count=1)
        open(swt, "w", encoding="utf-8").write(s)


def rebuild_recipe_strip(latest=4):
    """Keep the home page recipe strip to the newest few."""
    p = os.path.join(SITE_ROOT, "index.html")
    if not os.path.exists(p):
        return
    s = open(p, encoding="utf-8").read()
    cards = "\n".join(recipe_card(r, strip=True) for r in recipe_list()[:latest])
    pat = re.compile(r'(<div class="sec-head"><h2>وصفات صحية</h2><a class="more" href="recipes(?:\.html)?">[^<]*</a></div>\s*<ul class="rgrid">).*?(</ul>)', re.S)
    if not pat.search(s):
        return
    s = pat.sub(lambda m: m.group(1) + cards + m.group(2), s, count=1)
    open(p, "w", encoding="utf-8").write(s)


def build_recipe(meta, body, live):
    """Render one recipe page from _templates/recipe.html."""
    tpl = open(RECIPE_TEMPLATE, encoding="utf-8").read()
    day = live.strftime("%Y-%m-%d")
    slug = meta["slug"]
    url = u("recipe-%s.html" % slug)
    meal = meta.get("meal", "")
    cuisine = meta.get("cuisine", "")
    prep = int(meta.get("prep", "0") or 0)
    cook = int(meta.get("cook", "0") or 0)
    serves = meta.get("serves", "")
    meta_spans = ["<span>وقت التحضير %d دقائق</span>" % prep,
                  "<span>%s</span>" % ("الطهي %d دقيقة" % cook if cook else "الطهي بلا طهي"),
                  "<span>تكفي %s أشخاص</span>" % serves]
    others = [r for r in recipe_list() if r["slug"] != slug]
    others.sort(key=lambda r: (r["meal"] != meal, r["date"]))
    related = "".join('<a class="rel" href="%s"><span class="r-cat">%s</span><span class="r-t">%s</span></a>'
                      % (r["file"], esc(r["meal"]), esc(r["title"])) for r in others[:2])
    ld = {"@context": "https://schema.org", "@type": "Recipe", "name": meta["title"],
          "description": meta.get("desc", meta.get("dek", "")), "inLanguage": "ar",
          "recipeCategory": meal, "recipeYield": "تكفي %s أشخاص" % serves,
          "prepTime": "PT%dM" % prep, "cookTime": "PT%dM" % cook,
          "author": {"@type": "Organization", "name": "مائدة"},
          "image": [SITE + "/" + meta.get("photo", "assets/og-default.png")],
          "mainEntityOfPage": {"@type": "WebPage", "@id": url}}
    out = (tpl.replace("{{TITLE}}", esc(meta["title"]))
              .replace("{{SHORT}}", esc(meta.get("short", meal)))
              .replace("{{DESC}}", esc(meta.get("desc", meta.get("dek", ""))))
              .replace("{{URL}}", url)
              .replace("{{JSONLD}}", '<script type="application/ld+json">%s</script>' % json.dumps(ld, ensure_ascii=False))
              .replace("{{KICKER}}", esc("وصفات صحية · %s · %s" % (meal, cuisine)))
              .replace("{{DEK}}", esc(meta.get("dek", "")))
              .replace("{{META}}", "".join(meta_spans))
              .replace("{{PHOTO}}", meta.get("photo", ""))
              .replace("{{ALT}}", esc(meta["title"]))
              .replace("{{CREDIT}}", esc(meta.get("credit", "")))
              .replace("{{BODY}}", body)
              .replace("{{RELATED}}", related))
    out = out.replace('<meta charset="utf-8">',
                      '<meta charset="utf-8">\n<meta name="maida-published" content="%s">' % day, 1)
    return out, day



def rebuild_search_index():
    """Regenerate assets/search-index.js from the articles and recipes on disk."""
    p = os.path.join(SITE_ROOT, "assets", "search-index.js")
    if not os.path.exists(p):
        return
    s = open(p, encoding="utf-8").read()
    m = re.search(r"window\.MAIDA_PAGES=(\[.*?\]);", s, re.S)
    if not m:
        return
    items = []
    for a in article_list():
        if a["title"]:
            items.append({"u": a["file"], "t": a["title"], "d": a["dek"], "c": a["cat"]})
    for r in recipe_list():
        if r["title"]:
            items.append({"u": r["file"], "t": r["title"], "d": r["dek"], "c": "وصفات"})
    blob = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    open(p, "w", encoding="utf-8").write(s[:m.start(1)] + blob + s[m.end(1):])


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
        # A piece may go live up to EARLY_MINUTES before its slot. GitHub's
        # scheduler delivers runs whenever it likes, often minutes before the
        # slot rather than after it; without this window such a run publishes
        # nothing and the slot waits for the next run, which can be an hour.
        if due_at > now + datetime.timedelta(minutes=EARLY_MINUTES) and not force:
            print(json.dumps({"not_due": name, "due_at": due_at.isoformat(), "now": now.isoformat()}, ensure_ascii=False))
            continue
        if len(body) < 800:
            raise SystemExit("refusing to publish %s: body too short (%d chars)" % (name, len(body)))
        live = today
        if meta.get("type", "").strip() == "recipe":
            page, day = build_recipe(meta, body, live)
            open(os.path.join(SITE_ROOT, "recipe-%s.html" % meta["slug"]), "w", encoding="utf-8").write(page)
            update_sitemap("recipe-%s" % meta["slug"], day, "0.6")
            update_feed(meta, "recipe-%s" % meta["slug"], day)
        else:
            page, day, daytxt = build(meta, body, live)
            open(os.path.join(SITE_ROOT, meta["slug"] + ".html"), "w", encoding="utf-8").write(page)
            update_sitemap(meta["slug"], day)
            update_feed(meta, meta["slug"], day)
            update_home(meta, meta["slug"], day, daytxt)
        shutil.move(path, os.path.join(DONE, name))
        published.append((meta["slug"], day))
    if published:
        rebuild_articles()
        rebuild_home_grid()
        rebuild_recipes_index()
        rebuild_recipe_categories()
        rebuild_recipe_strip()
        rebuild_search_index()
        cap_feed()
    print(json.dumps({"published": published}, ensure_ascii=False))


if __name__ == "__main__":
    main()
