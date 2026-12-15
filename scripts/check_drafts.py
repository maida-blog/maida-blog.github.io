#!/usr/bin/env python3
"""Validate every draft's header before it reaches the publishing queue.

The scheduled publisher reads _drafts/ from the drafts branch. A single draft
with a broken header makes it exit before publishing anything, which costs a
slot. This check runs on every push to the drafts branch and locally before a
push, so a bad header is caught where it is cheap.

Exit code 0 means every draft is well formed. Exit code 1 lists the problems.
"""
import datetime
import os
import re
import sys

REQUIRED = ("date", "slug", "title", "status")
VALID_STATUS = ("ready", "draft")
MIN_BODY_READY = 800


def parse(path):
    raw = open(path, encoding="utf-8").read()
    if not raw.startswith("---"):
        raise ValueError("file does not start with a frontmatter block")
    parts = raw.split("---", 2)
    if len(parts) < 3:
        raise ValueError("frontmatter block is not closed with a second ---")
    meta = {}
    for line in parts[1].splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ValueError("frontmatter line without a key: %r" % line)
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip()
    return meta, parts[2]


def check(path):
    problems = []
    name = os.path.basename(path)
    try:
        meta, body = parse(path)
    except ValueError as e:
        return ["%s: %s" % (name, e)]
    for key in REQUIRED:
        if not meta.get(key):
            problems.append("%s: missing frontmatter key %r" % (name, key))
    if meta.get("date"):
        try:
            datetime.date.fromisoformat(meta["date"])
        except ValueError:
            problems.append("%s: date is not YYYY-MM-DD: %r" % (name, meta["date"]))
    slot = meta.get("time", "")
    if slot and not re.match(r"^\d{2}:\d{2}$", slot):
        problems.append("%s: time must be HH:MM, got %r" % (name, slot))
    if meta.get("status") and meta["status"] not in VALID_STATUS:
        problems.append("%s: status must be one of %s, got %r" % (name, VALID_STATUS, meta["status"]))
    if meta.get("slug") and meta["slug"] != name[:-3]:
        problems.append("%s: slug %r does not match the filename" % (name, meta["slug"]))
    if meta.get("status") == "ready" and len(body.strip()) < MIN_BODY_READY:
        problems.append("%s: body is %d chars, a ready draft needs %d" % (name, len(body.strip()), MIN_BODY_READY))
    is_recipe = meta.get("type", "").strip() == "recipe"
    if is_recipe and not meta.get("photo"):
        problems.append("%s: a recipe draft needs a photo field" % name)
    if not is_recipe and not meta.get("category"):
        problems.append("%s: missing frontmatter key 'category'" % name)
    # Image files live on main, not on the drafts branch, so existence cannot be
    # checked here; only the shape of the path is checked.
    for key in ("image", "ogimage", "photo"):
        val = meta.get(key)
        if val and not re.match(r"^(assets/[A-Za-z0-9_./-]+\.(jpg|jpeg|png|webp|svg)|https?://)", val):
            problems.append("%s: %s is not a usable path: %r" % (name, key, val))
    return problems


def main():
    drafts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_drafts")
    if not os.path.isdir(drafts):
        print("no _drafts directory at %s" % drafts)
        return 1
    problems = []
    count = 0
    for name in sorted(os.listdir(drafts)):
        if not name.endswith(".md") or name.lower() in ("readme.md", "index.md"):
            continue
        count += 1
        problems.extend(check(os.path.join(drafts, name)))
    if problems:
        print("draft header check failed (%d problems in %d drafts):" % (len(problems), count))
        for p in problems:
            print("  " + p)
        return 1
    print("draft header check passed: %d drafts" % count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
