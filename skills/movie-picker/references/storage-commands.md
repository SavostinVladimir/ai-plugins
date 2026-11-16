# Storage commands

Run `scripts/library.py` relative to this skill's directory using Python 3.11+. Supply structured input in a UTF-8 JSON file rather than interpolating user text into shell arguments. Outputs and errors are English JSON for the agent; localize user-facing explanations.

## Setup and reading

```bash
python3.11 scripts/library.py configure /absolute/user/chosen/library
python3.11 scripts/library.py context
python3.11 scripts/library.py show-title TITLE_ID
python3.11 scripts/library.py show-session SESSION_ID
python3.11 scripts/library.py rebuild-index
```

`configure` initializes missing library files without overwriting existing data and writes the local `config.toml` after successful initialization. It requires a user-chosen absolute path. `--config /path/config.toml` selects a different skill-local configuration; `--library /absolute/path` directly selects a library for this call. Put these global options before the command. An unconfigured library is an error, not a reason to silently invent a path.

`context` returns the compact index, full profile, and summaries of recent sessions. Use `context --recent 3` to control that number. `show-title` returns its document under `card`; `show-session` returns its document under `session`, matching the save commands. Read relevant cards and full sessions separately as needed. Missing or stale indexes are rebuilt; a failed derived-index write produces a warning while readable cards remain available.

## Start a session or update its memory

Write a JSON file such as:

```json
{
  "request_summary": "A light French comedy for tonight.",
  "current_constraints": {
    "kind": "movie",
    "country": {"values": ["France"], "strict": false}
  }
}
```

```bash
python3.11 scripts/library.py save-session --input /tmp/session-input.json
```

Keep the returned `session.id`. Later `save-session` calls include this ID and changed fields; omitted fields are preserved. Add full intended lists for `directions`, `rounds`, `unresolved_feedback`, and `process_notes` when changing them. Record recommendations in rounds, not in title cards. Set `state` to `selected` on a choice, or `ended_without_choice` on an explicit stop. A selection never implicitly creates a card.

## Save feedback

Example input for a newly identified work (fictional title):

```json
{
  "title": "Example Film",
  "year": 2020,
  "kind": "movie",
  "countries": ["France"],
  "genres": ["Comedy"],
  "watch_status": "completed",
  "user_rating": 8,
  "impression": "Enjoyed the dialogue."
}
```

```bash
python3.11 scripts/library.py save-title --session SESSION_ID --input /tmp/title-input.json
```

Use the returned ID for later corrections. A patch might contain only `id` and `user_rating`. For a season patch use `season_feedback: [{"season": 2, "user_rating": 6}]`; do not set an overall score unless the user supplied one. Existing seasons and omitted fields survive updates. To remove an overall rating or impression explicitly, set it to null. Source metadata uses `sources` from the data contract; the fictional example has none.

Read `card_saved`, `change_kind`, `index_saved`, `session_recorded`, and `warnings`. `change_kind` is `added`, `updated`, or `unchanged`. For an unchanged card, the two derived-write flags are null because no write was attempted. Confirm actual changes immediately, separating additions from updates. Warnings can describe partial success even when `ok` is true. Failed card writes return `ok: false`; never count them as saved.

## Profile and cumulative summary

```bash
python3.11 scripts/library.py save-profile --input /tmp/profile-input.json
python3.11 scripts/library.py summary --session SESSION_ID
```

For `save-profile`, provide the complete intended `explicit_preferences` and/or `hypotheses` list after reading the current profile. Omitted lists remain unchanged.

Use `summary` after a selection or explicit stop and when asked for changes so far. Read the actual titles, years, and scores from its `added`/`updated` lists. Localize labels and details. If both lists are empty, say the library did not change during this session. A newly added card that is later corrected remains one addition. Errors, unresolved reports, recommendation-only works, and choices are never counted.

## Isolated use

```bash
python3.11 scripts/library.py --library /absolute/scratch/library init
python3.11 scripts/library.py --library /absolute/scratch/library context
```

These calls do not alter the skill's configured path. Never use real personal data for a test library.
