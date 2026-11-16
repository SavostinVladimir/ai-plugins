# Library data contract

The library is independent of the skill installation. `config.toml` contains its absolute `library_path`. Python 3.11+ reads this skill-local TOML; it is not a Codex setting. Files use UTF-8 JSON and `schema_version: 1`.

```text
<library_path>/
  index.json
  profile.json
  titles/<title_id>.json
  sessions/<session_id>.json
```

Use the helper for writes. Shared skills may use the same contract with sequential writes; simultaneous writers are outside this version. Internal names and agent-written summaries are English. Proper names and the user's original wording may retain their original language.

## Title cards: the source of truth

Each card contains:

| Field | Value |
| --- | --- |
| `id`, `schema_version` | Stable internal identifier and format version |
| `title`, `original_title`, `aliases` | Recognizable title, nullable original title, alternative-title list |
| `year`, `kind` | Release year or first series year, nullable; `movie` or `series` |
| `genres`, `countries` | English genre names and production-country names; lists, or null when unknown |
| `runtime_minutes` | Positive film or typical episode duration, or null |
| `series_info` | Object with known `season_count`, `story_complete`, `checked_at`; otherwise null |
| `watch_status` | `unknown`, `planned`, `watching`, `completed`, `dropped` |
| `progress` | Known viewing progress as an object or brief user-derived text, otherwise null |
| `user_rating` | Number in 0–10, or null; never a public site's score |
| `impression` | Optional user impression, or null |
| `season_feedback` | List of objects: `season`, `user_rating`, optional `impression` |
| `sources` | List of metadata sources: `url`, `fields`, `checked_at` |
| `updated_at` | Timestamp managed by the helper |

Unknown is null, not an invented value. An empty alias/feedback/source list means no entries. Country lists support co-productions. Overall and season scores are independent, and a season patch preserves other seasons. A user's viewing report need not contain a score or impression.

The helper matches supplied titles/aliases, year, and format before generating a new ID. Reuse an existing `id` after identifying a work. Different years remain different works. If matching remains ambiguous, clarify before writing. Automatic matching is a duplicate-reduction aid, not authority to resolve ambiguous user intent. Unresolved reports belong in session memory.

## Index

`index.json` contains `schema_version`, `updated_at`, and `titles`: IDs, names, aliases, year, kind, genres, countries, viewing status, overall rating, short season-rating summaries, and relative `record_path`. It is derived from cards. `context` and `rebuild-index` rebuild it from current cards, retaining an unchanged index when possible. A missing, stale, or corrupt index does not destroy card ratings.

## Taste profile

`profile.json` contains `schema_version`, `updated_at`, `explicit_preferences`, and `hypotheses`.

An explicit preference uses `id`, `statement`, `scope` (for example `all`, `movie`, or `series`), and `evidence` linking to the user's statement or a session. Preserve whether the user expressed a preference or a prohibition.

A hypothesis uses `id`, `statement`, `confidence` (`low`, `medium`, `high`), `evidence`, and `counterevidence`. Evidence entries may reference `title_id`, `session_id`, or a short attributed user statement. Keep contrary evidence. These are qualitative judgments, not statistically calibrated scores. Agent-written statements are English; communicate them to the user in their language when relevant.

Temporary constraints live in sessions. A profile update may remove or revise an incorrect rule; it does not alter personal ratings. `save-profile` replaces only the explicitly supplied preference/hypothesis lists, so read the current profile and preserve unrelated entries.

## Sessions

A session is one selection process with all rounds. New chats normally start new sessions; use previous history for personalization. Explicit continuation is supported by reusing an existing session ID after confirming its conditions, but automatic cross-chat resumption is not required. For standalone feedback, create a short session without recommendation rounds.

Fields:

- `id`, `schema_version`, `started_at`, `updated_at`, `state`: `active`, `selected`, or `ended_without_choice`.
- `request_summary`, `current_constraints`: short English description and conditions, distinguishing country preferences from strict filters.
- `directions`: offered directions and confirmed reactions.
- `rounds`: objects containing `number`, `recommendations`, `favorites`, `choice`, and confirmed `feedback`. Identify recommended works by title/year and source URL or an existing card ID. Store no independently editable copies of personal scores.
- `feedback_refs`: references to saved title cards; created automatically when a card is saved in the session.
- `catalog_changes`: helper-managed `title_id`, `change_kind` (`added` or `updated`), and changed `fields`. Creation in this session takes precedence over later edits. No score copies.
- `unresolved_feedback`: user reports awaiting identification or rating-scope clarification.
- `process_notes`: optional evidence-based observations for a future requested improvement of the skill.

Save a session after each round and substantive response. When patching `rounds` or other lists, supply the complete intended list after reading the existing session. `save-session` preserves omitted fields and refuses manually supplied `catalog_changes` and `feedback_refs`, which the card writer maintains.

## Saving results and partial failure

Each JSON write is atomic. Card, index, and session writes are separate: inspect all result fields and warnings. A saved card is authoritative even if rebuilding the index fails. A failed session write cannot guarantee a complete later cumulative total; report that limitation. Never infer success from an attempted command or silently switch library paths.

Use the summary's `added` and `updated` lists for cumulative notifications. It loads current card values and counts each card once. A no-op card save creates no change event. If a referenced card cannot be read, the summary has `complete: false` and a warning; do not present it as a complete total.
