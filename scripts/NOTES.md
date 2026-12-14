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
