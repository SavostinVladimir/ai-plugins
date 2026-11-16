# Movie Picker implementation

Implemented and installed on 2026-11-16.

## Scope and language

The implementation follows the reviewed [specification 0.4](spec.md). The subsequent user request authorized implementation and required English skill internals with replies in the language of the user's current message. The earlier specification-stage restrictions on implementation remain historical context, not a restriction on this delivery.

Instructions, UI metadata, code, field names, enum values, and agent-written memory summaries are English. Original film titles and verbatim user feedback remain user data and may retain their original language. User-facing questions, recommendations, saving confirmations, and errors are localized by the agent.

## Delivered files

- [Skill entry point](../../skills/movie-picker/SKILL.md)
- [Local configuration](../../skills/movie-picker/config.toml)
- [UI metadata](../../skills/movie-picker/agents/openai.yaml)
- [Data contract](../../skills/movie-picker/references/data-contract.md)
- [Storage commands](../../skills/movie-picker/references/storage-commands.md)
- [Standard-library persistence helper](../../skills/movie-picker/scripts/library.py)
- [Persistence tests](../../tests/test_movie_picker.py)

This is a standalone skill, independent of the repository's framework installer. A verified copy of the six runtime files is installed at `~/.codex/skills/movie-picker`. Existing skills and native Codex configuration were not modified.

The runtime requires Python 3.11+ and has no third-party dependencies. `config.toml` initially has an empty `library_path`. At first use, the agent asks the user to choose an absolute path and initializes the library there. No real viewing library was created, and fictional test data was not included in the installation.

## Storage behavior

The helper reads and writes title cards, a derived index, taste preferences and hypotheses, and short selection sessions. It preserves omitted card fields and other seasons during corrections. Identity matching retains previous title names as aliases, distinguishes release years, and rejects ambiguous matches.

Each file write is atomic. Card, index, and session updates report partial failures explicitly. Session accounting distinguishes additions, updates, and unchanged feedback; a new card remains one addition after later corrections. Summary output reads current card values rather than a second editable copy of personal ratings.

Recommendations and selections remain session history until the user supplies viewing feedback or explicitly requests a planned card. Country preferences permit up to two well-matched alternatives in a normal five, while explicit country restrictions remain strict. Saved process notes do not automatically rewrite the skill.

## Verification

- The repository suite passed all **46 tests**, including **17 new persistence tests**. After normalizing read-command response keys, the affected 17 tests passed again, including CLI round trips.
- Persistence tests cover card corrections, seasonal and overall score separation, alias matching and remakes, invalid feedback, stale/missing/corrupt indexes, retained profile data, recommendation-only sessions, session summaries, atomic replacement, and partial write failures.
- Skill frontmatter and UI YAML were parsed with the system Ruby YAML parser. English-only authored runtime files and absence of scaffold placeholders were checked.
- The bundled `quick_validate.py` was attempted but could not run because its PyYAML dependency was unavailable. It is not a runtime dependency; a passing bundled-validator result is not claimed.
- An independent agent exercised four conversation turns with a fictional library. It produced five recommendations and two favorites, recorded one addition and one update, corrected a rating without another addition, preserved existing data, and switched from Russian to English with the user. All 15 checks passed.
- A follow-up conversation produced three personalized directions in Russian, then honored an English request for French-only films. It returned the three eligible unseen works, two favorites, and an explicit shortage explanation. No extra cards were created; all 16 checks passed.
- The first forward-test runner initially selected an old Python interpreter and misread one response key. It recovered. Read and save commands now consistently return `card` or `session`, and the follow-up verified those keys without execution problems.
- All six installed runtime files were compared byte-for-byte with the source using SHA-256 hashes.

These checks exercise fixture data and storage operations. They do not establish recommendation quality for the user's actual taste or verify live external film metadata providers. Personalization improves as real user feedback is supplied.

## First use

Invoke `$movie-picker` with a viewing request. The skill asks for a library location when none is configured, then supports an optional initial set of ratings or proceeds with an empty library. No API keys or separate server are required.
