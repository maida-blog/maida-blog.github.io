# Publisher notes

## Timezone: never trust the runner's tz database

The GitHub Actions runner resolves `Africa/Casablanca` to **UTC+0**, but Morocco is
**UTC+1** all year except Ramadan (verified against a live time service on 2026-12-14:
12:14 local at 11:14 UTC). With `zoneinfo.ZoneInfo("Africa/Casablanca")` every slot was
compared an hour early, so a 12:00 piece was not due at 11:00 UTC, the run published
nothing, and the piece waited for the next cron three hours later.

`publish.py` therefore pins the offset:

```python
TZ = datetime.timezone(datetime.timedelta(hours=1), "Africa/Casablanca")
```

Do not switch this back to `zoneinfo`. If Morocco's offset ever changes, change this
constant and the four crons in `.github/workflows/publish.yml` together: the crons are
07:00, 11:00, 15:00 and 19:00 UTC for the 08:00, 12:00, 16:00 and 20:00 local slots.
During Ramadan the country drops to UTC+0, so the crons need to move an hour later for
those weeks.

Diagnostic: the publisher prints one `{"not_due": ...}` line per draft with the computed
`due_at` and `now`, so a run log shows the offset it actually used.

## Before writing a piece: check the title against the live site

Every new piece's title is checked against every live article before a word is written, not at the slot. A duplicate found while writing costs a minute; found the night it is due it costs a slot, and once it nearly replaced a better article with a weaker one (the tea and iron piece, 14 December 2026).

The check: list the `<h1>` of every article on main, normalise the Arabic (drop ؟ and punctuation, collapse spaces), and compare with the planned title. Then look at near-matches too: two pieces can share a subject as long as the question each answers is visibly different, and the title should say which.

## The publishing plan sheet is part of publishing

The plan lives in the Google Sheet «خطة النشر — مائدة», id 14VYKJbbWNYafhv_VKLYaVKdwFrr-pXeNvTh2yEEYQOY. After each slot goes live, its row's status becomes «نُشر», and a piece written but not yet published is «مكتوب — في الانتظار». If the sheet and the site disagree, he is the one who notices, so the update happens at publishing time, not as a cleanup job later.

## Every push to drafts runs the header check

`scripts/check_drafts.py` validates every draft's header: the frontmatter block is present and closed, the required keys exist, the date is a real YYYY-MM-DD, `time` is HH:MM, `status` is ready or draft, the slug matches the filename, a ready draft's body is long enough, and a recipe has a photo while an article has a category. The workflow `.github/workflows/check-drafts.yml` runs it on every push to the drafts branch, so a malformed header cannot reach the queue and stop the scheduled publisher before it publishes anything.

On 15 December 2026 one broken header did exactly that: the 16:00 slot was missed and the publish job failed. The check exists so it cannot happen again. Run it locally too, before pushing: `python3 scripts/check_drafts.py`.

## Slot timing: triggers after the slot, and a 15-minute early window

GitHub delivers scheduled runs late and sometimes delivers a trigger from
before the slot, so a run at :00 published nothing and the slot waited for the
next run. Two changes fix that:

- the crons fire at :05, :25 and :45 of each slot hour (07, 11, 15, 19 UTC), so
  a delivered run is always at or after the slot it serves;
- `publish.py` treats a draft as due up to `EARLY_MINUTES` (15) before its slot,
  so a run that lands a few minutes early still publishes it.

Both numbers belong together: if you change the crons, check EARLY_MINUTES still
covers the gap between a trigger and the slot.
