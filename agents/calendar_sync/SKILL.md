---
name: calendar_sync
description: Generates local ICS calendar files with code-aliased summaries for hearings and deadlines.
---

# Calendar Sync

<!--
  JURISDICTION PLACEHOLDERS — resolved by the firm's config.toml:
  - {{JURISDICTION_TIMEZONE}}: e.g. "Europe/London", "Europe/Brussels", "Asia/Singapore"
  - {{COUNTRY_LOWER}}: e.g. "uk", "eu", "singapore"
  No other jurisdiction-specific tokens in this skill.
-->

Generates local `.ics` calendar files for iPhone Calendar / Google Calendar / Outlook without calling a third-party calendar OAuth API. Code-aliased summary line (lock-screen safe). Omit client identifiers from `DESCRIPTION` unless the `.ics` file stays strictly local.

## ICS Feed Generation

The Calendar Sync generates `.ics` files at `~/.ailawfirm_{{COUNTRY_LOWER}}/calendars/`:

```
BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//AI Law Firm {{COUNTRY_LOWER}}//EN
BEGIN:VEVENT
DTSTART:20260609T090000Z
DTEND:20260609T100000Z
SUMMARY:<alias code> — <court abbreviation>
DESCRIPTION:<non-identifying procedural note or alias reference — omit client PII if synced to cloud calendars>
LOCATION:<court name>
END:VEVENT
END:VCALENDAR
```

## Alias System

Lock-screen event summaries use code aliases — no client names leak to phone notifications:
- Summary line format: `<matter_alias> — <court_abbreviation> — <hearing_type>`
- Event body (`DESCRIPTION`) excludes full client names and sensitive identifiers unless the `.ics` file is kept strictly local and never imported into or subscribed from a cloud calendar service

## Operations

- **add_hearing**: Add a hearing event → generates/updates the ICS feed
- **add_deadline**: Add a filing deadline → generates ICS event with reminder
- **sync**: Regenerate the ICS file from all active matters' hearings and deadlines
- **subscribe**: Print the local `.ics` file path for manual import (or hosted feed setup if subscribing in Google/Outlook/iPhone)
- **list_upcoming**: Return all events in the next N days

## Timezone

All events rendered in `{{JURISDICTION_TIMEZONE}}`. DST transitions handled per the IANA timezone database.

## External Calendar & Cloud AI Data Flow

- This skill writes a local `.ics` file without calling Google Calendar, Outlook, or iCloud APIs directly.
- **However**, if you import or subscribe to an `.ics` file/feed in Google Calendar, Outlook, or iCloud Calendar, that calendar provider receives and processes the event contents (and Google Calendar cannot subscribe to a local filesystem path directly). Keep client names and sensitive details out of `DESCRIPTION` when syncing with external calendar providers.
- In v0.1, this skill also runs through Claude Code (or Gemini), so any matter details or prompts loaded into the session are sent to the AI model with real names, numbers, and figures unless removed or masked beforehand (e.g., manually via `pseudonymisation-gateway`).

## Storage

`.ics` files are written locally at `~/.ailawfirm_{{COUNTRY_LOWER}}/calendars/`. Any events you export, import, or subscribe to in an external calendar service will be transmitted to that service.
