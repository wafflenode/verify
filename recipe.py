#!/usr/bin/env python3
"""WaffleNode Recipe v1 — independent Python implementation (hashlib only).

This is the stranger's-code check on the public specification: given a
lock's public data and its bound beacon round's randomness, anyone can
recompute the draw and must land on the identical result.

  seed  = SHA-256(b"waffle-recipe-v1" + b"\\x00" + randomness + lock_hash)
  stream: block_i = SHA-256(seed + uint32BE(i)); big-endian uint32 words,
          in order, across all rounds; rejected samples consumed.
  pick(k): limit = 2**32 - (2**32 % k); discard x >= limit; return x % k.
  List round: Fisher-Yates from the ORIGINAL list each round, i from n-1
          down to 1, j = pick(i+1). Winner = top of the final round.

Usage:
  recipe.py --entries entries.json --rounds 3 --randomness <hex> --lock-hash <hex>
  recipe.py --picks <k> <count> --randomness <hex> --lock-hash <hex>
  recipe.py --dice 10d100 --randomness <hex> --lock-hash <hex>
Entries JSON: a list of strings (the list as entered). Output: JSON.
Number draws replay via --entries with the range as strings; coin flips
via --entries '["Heads", "Tails"]' with --rounds = the flip count.
"""
import argparse
import hashlib
import json
import sys

DOMAIN = b"waffle-recipe-v1" + b"\x00"


def sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def recipe_seed(randomness: bytes, lock_hash: bytes) -> bytes:
    assert len(randomness) == 32 and len(lock_hash) == 32
    return sha256(DOMAIN + randomness + lock_hash)


class Stream:
    def __init__(self, seed: bytes):
        self.seed = seed
        self.block_index = 0
        self.block = b""
        self.off = 0

    def word(self) -> int:
        if self.off + 4 > len(self.block):
            self.block = sha256(self.seed + self.block_index.to_bytes(4, "big"))
            self.block_index += 1
            self.off = 0
        v = int.from_bytes(self.block[self.off:self.off + 4], "big")
        self.off += 4
        return v

    def pick(self, k: int) -> int:
        limit = 2**32 - (2**32 % k)
        while True:
            x = self.word()
            if x < limit:
                return x % k


def derive_list_rounds(entries, rounds, randomness: bytes, lock_hash: bytes):
    stream = Stream(recipe_seed(randomness, lock_hash))
    out = []
    for _ in range(rounds):
        a = list(entries)
        for i in range(len(a) - 1, 0, -1):
            j = stream.pick(i + 1)
            a[i], a[j] = a[j], a[i]
        out.append(a)
    return out


def derive_dice_rolls(count: int, sides: int, randomness: bytes, lock_hash: bytes):
    """Dice mapping (plan §4.5): each die, in order, is pick(sides) + 1.
    Returns (rounds_data, winner) in the recorded shape: one round whose
    entries are the rolls as strings, winner = the total as a string."""
    stream = Stream(recipe_seed(randomness, lock_hash))
    rolls = [stream.pick(sides) + 1 for _ in range(count)]
    return [[str(r) for r in rolls]], str(sum(rolls))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entries")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--randomness", required=True)
    ap.add_argument("--lock-hash", required=True)
    ap.add_argument("--picks", nargs=2, type=int, metavar=("K", "COUNT"))
    ap.add_argument("--dice", metavar="SPEC", help='dice spec like "10d100"')
    args = ap.parse_args()
    randomness = bytes.fromhex(args.randomness)
    lock_hash = bytes.fromhex(args.lock_hash)
    if args.dice:
        m = args.dice.split("d")
        count, sides = int(m[0]), int(m[1])
        rounds_data, winner = derive_dice_rolls(count, sides, randomness, lock_hash)
        print(json.dumps({"rounds_data": rounds_data, "winner": winner}))
        return
    if args.picks:
        k, count = args.picks
        stream = Stream(recipe_seed(randomness, lock_hash))
        print(json.dumps([stream.pick(k) for _ in range(count)]))
        return
    with open(args.entries, "r", encoding="utf-8") as f:
        entries = json.load(f)
    rounds = derive_list_rounds(entries, args.rounds, randomness, lock_hash)
    print(json.dumps(rounds, ensure_ascii=False))


if __name__ == "__main__":
    main()
