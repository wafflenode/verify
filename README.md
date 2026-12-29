# WaffleNode — independent draw checks

WaffleNode (wafflenode.com) runs random draws — list draws, number
draws, dice rolls, coin flips — where the result is decided by a
public random number from the League of Entropy, mixed with the
locked entry list by a fixed, published recipe. Nobody has to take
the site's word for any of it. This repo is the outside check.

## What lives here

- **`check_draws.py`** — a small script (Python standard library
  only) that replays every draw on the site from public data and
  recomputes both of each draw's seals.
- **`recipe.py`** — a pinned copy of the recipe: the exact shuffle
  math the site publishes at https://wafflenode.com/recipe.py.
- **`SEALS.md`** — how the two seals on every lock and draw are
  built, field by field, so anyone can recompute them.
- **`.github/workflows/weekly-check.yml`** — a GitHub Actions job
  that runs the script every Monday at 12:00 UTC, and on demand.

## What a run does

1. Downloads the recipe fresh from wafflenode.com and compares it,
   byte for byte, with the pinned copy in this repo. If they ever
   differ, the run fails loudly and checks nothing. The recipe is
   frozen — a future change would ship as a *new* recipe version
   next to the old one, never as a silent edit — so a mismatch is
   an alarm, not an update.
2. Walks the site's public wall and collects every draw ever made.
3. For each draw, pulls its public record and re-derives the result
   from the locked entries and the public number, using the
   downloaded recipe.
4. Recomputes the draw's two seals — the seal placed on the list
   when it locked, and the seal placed on the finished draw — from
   the public record alone, following `SEALS.md`, and fails the
   draw if either seal differs from the one recorded.
5. Prints one line per draw — `PASS`, `FAIL`, `PENDING` (still
   waiting on its public number; a state, not an error), or `SKIP`
   (a pre-beacon draw with no lock to replay from) — and a summary.
   The run's exit code is non-zero if any draw fails.

## How to read a run

Open the **Actions** tab. Each run is a public log with a timestamp,
the exact code that ran, and a line for every draw on the site.
A green run means every replayable draw on wafflenode.com
re-derived, on GitHub's computers, to exactly the result recorded
on its proof page — and both of its seals recomputed to the values
recorded there. A red run shows which draw failed and which
field differed.

## Run it yourself

You don't need an account or anyone's permission — just this one file:

```
python3 check_draws.py
```

Or skip the script entirely: every proof page on wafflenode.com
prints its ingredients (the locked list, the lock seal, the public number,
the recipe version), and the recipe is a free download from the site.
Anyone's code that follows the recipe lands on the same result.

## What this does not do

The script only *reads* public pages. It has no access to the site
beyond what any visitor has, no keys, and no way to change a draw.
It is a witness, not a participant.

## Pre-launch test

On December 28, 2026, before the site opened, 1,000 test draws —
250 per tool (list, number, dice, coin), including edge cases —
were created on wafflenode.com and replayed from public records:
**1,000 checked, 1,000 matched, 0 failed.**

The first public re-check of the whole wall, including those
draws, ran in this repo on December 28, 2026:
[Weekly draw check — run 1](https://github.com/wafflenode/verify/actions/runs/52347542513)

Those test draws come off the site at launch; this note stays
as the record that the check ran and passed.
