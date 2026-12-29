# The seals — how to recompute them yourself

Every WaffleNode lock and every finished draw carries a **seal**: a
SHA-256 fingerprint of exactly what went into it. The site checks the
seals itself, but you don't have to take its word for that either —
this page is the full construction, and `check_draws.py` in this repo
recomputes both seals for every draw, from the public record alone,
on every run.

A seal is the SHA-256 (lowercase hex) of one JSON string, built
exactly the way JavaScript's `JSON.stringify` builds it:

- Object keys appear in **exactly the order listed below**. The
  order is part of the seal.
- No spaces: items are joined with `,` and keys with `:`.
- Strings are double-quoted. Non-ASCII characters — emoji, accented
  letters — appear **literally**, never as `\uXXXX` escapes. (In
  Python: `json.dumps(obj, ensure_ascii=False, separators=(",", ":"))`
  produces the identical string.)
- Numbers are plain decimal integers; a missing value is `null`.
- The string is encoded as UTF-8 and hashed with SHA-256.

Every field comes from the draw's one public record,
`https://wafflenode.com/api/v/<code>`. The field names below are the
names inside the seal; where the public record calls a field
something else, that is noted.

## The lock seal (`lock_hash`)

Computed the moment a list locks — before its public number exists.
The payload, in order:

| # | Field | What it is |
|---|-------|------------|
| 1 | `v` | Always `3`. |
| 2 | `lock` | Always `1`. Marks this as a lock seal. |
| 3 | `code` | The draw's six-letter code. |
| 4 | `kind` | `list`, `number`, `dice`, or `coin`. |
| 5 | `description` | The description exactly as entered. |
| 6 | `host` | The host's call sign at lock time. |
| 7 | `account` | The host's account id, or `null`. (Record field: `host_account`.) |
| 8 | `rounds` | The number of rounds (flips, for a coin draw). |
| 9 | `rounds_method` | How the rounds were set: `typed`, `dice-tool`, or `dice <n>d6`. |
| 10 | `dice` | The lock's own dice field: the dice that set the round count on a number draw, otherwise `null`. (Record field: `lock_dice` — **not** `dice`; see the note below.) |
| 11 | `entries` | The entry list, in the order entered. A dice draw's entries are its one spec string, e.g. `["2d6"]`; a coin draw's are `["Heads", "Tails"]`. |
| 12 | `target_round` | The public-number round this lock is bound to. |
| 13 | `chain_hash` | The randomness network's chain hash. |
| 14 | `salt` | A 128-bit random value (32 hex characters), generated at lock time. |
| 15 | `prev` | The previous lock's seal, or the string `"GENESIS"` for the first lock. (Record field: `prev_lock_hash`.) |
| 16 | `t` | The lock time: integer milliseconds since the Unix epoch. (Record field: `locked_at_ms`.) |

**The `dice` trap.** The public record has two dice fields. `dice`
is the *finished draw's* value — on a dice draw, the numbers that
were rolled. The lock sealed the *lock's* dice field, which the
record carries separately as `lock_dice`. Recompute a lock seal
from `dice` and every finished dice draw will mismatch; use
`lock_dice`.

**The salt** is published in the record once the draw completes.
While a draw is still waiting on its number, the salt is withheld:
without it, nobody can work backwards from the published seal to a
small entry list by guessing. Once the result is public, the whole
list is public anyway, and the salt comes out so anyone can
recompute the seal.

## The draw seal (`draw_hash`, hash version 3)

Computed when the public number lands and the result is derived.
The payload, in order:

| # | Field | What it is |
|---|-------|------------|
| 1 | `v` | Always `3`. |
| 2 | `prev` | The previous draw's seal, or `"GENESIS"` for the first draw. (Record field: `prev_hash`.) |
| 3 | `t` | The draw's creation time, exactly as stored: an ISO-8601 UTC string such as `"2026-12-28T20:50:16.658Z"`. (Record field: `created_at`.) |
| 4 | `code` | The draw's code — the same code as its lock. |
| 5 | `kind` | As in the lock seal. |
| 6 | `description` | As in the lock seal. |
| 7 | `host` | As in the lock seal. |
| 8 | `rounds` | As in the lock seal. |
| 9 | `rounds_method` | As in the lock seal. |
| 10 | `dice` | The finished draw's dice value: the rolled numbers on a dice draw; on other kinds, the lock's dice field copied across; otherwise `null`. (Record field: `dice`.) |
| 11 | `entries` | The entry list, as locked. |
| 12 | `rounds_data` | Every round's full order, as derived by the recipe. |
| 13 | `winner` | The result: the top entry of the final round (the total, for a dice draw). |
| 14 | `account` | The host's account id, or `null`. (Record field: `host_account`.) |
| 15 | `lock_hash` | The lock seal above — the draw seal binds itself to its lock. |
| 16 | `chain_hash` | As in the lock seal. |
| 17 | `round` | The public-number round the result came from. (Record field: `beacon_round`.) |
| 18 | `randomness` | That round's randomness (hex). (Record field: `beacon_randomness`.) |
| 19 | `signature` | That round's signature (hex). (Record field: `beacon_signature`.) |
| 20 | `recipe` | The recipe version that derived the result — currently `1`. (Record field: `recipe`.) |

A draw that is still waiting on its public number has a lock seal
but no draw seal yet. Draws from before the site's launch carried
earlier hash versions; every draw since the launch is version 3,
built exactly as above.
