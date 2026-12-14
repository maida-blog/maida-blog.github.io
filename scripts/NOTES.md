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
