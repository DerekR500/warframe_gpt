"""
capacity.py — deterministic mod-capacity math (NO AI).

Assumptions (documented simplifications for the MVP):
  - Frame is rank 30 with an Orokin Reactor  -> base capacity 60.
  - Every mod is at MAX RANK (drain = baseDrain + fusionLimit).
  - Only the frame's INNATE polarities are used (no extra Forma assumed);
    regular mods are optimally placed to minimise drain.
  - Exilus slot is unpolarised (frames have no innate exilus polarity).
"""

import math
from collections import Counter

BASE_CAPACITY = 60          # rank 30 (30) doubled by an Orokin Reactor


def mod_max_drain(mod):
    base = mod.get("baseDrain") or 0
    rank = mod.get("fusionLimit") or 0
    return abs(base) + rank

def matched_drain(drain):
    """Matching polarity: 50% off, rounded UP."""
    return math.ceil(drain / 2)


def mismatched_drain(drain):
    """Mismatched polarity: +25%, rounded to nearest (half up)."""
    return math.floor(drain * 1.25 + 0.5)


def aura_capacity(drain, slot_polarity, mod_polarity):
    """Capacity an aura ADDS (auras give capacity, not cost)."""
    if slot_polarity and mod_polarity == slot_polarity:
        return drain * 2                       # match -> double
    if slot_polarity is None:
        return drain                           # unpolarised -> plain drain
    return math.floor(drain * 0.8)             # mismatch -> 80%, round down


def compute_capacity(frame, build, mods_by_name):
    """Return the capacity readout for a validated build.

    build = {"aura":name, "exilus":name|None, "mods":[8 names], ...}
    mods_by_name = {name: mod record} for polarity/drain lookups."""

    # 1) total capacity = base + aura contribution
    aura_mod = mods_by_name[build["aura"]]
    aura_add = aura_capacity(mod_max_drain(aura_mod),
                             frame.get("aura"), aura_mod.get("polarity"))
    total_capacity = BASE_CAPACITY + aura_add

    # 2) regular-mod drain: greedily match highest-drain mods to innate slots
    innate = Counter(frame.get("polarities", []))   # available matching slots
    by_polarity = {}
    for name in build["mods"]:
        m = mods_by_name[name]
        by_polarity.setdefault(m.get("polarity"), []).append(m)

    used = 0
    for polarity, group in by_polarity.items():
        group.sort(key=mod_max_drain, reverse=True)  # discount biggest first
        slots = innate.get(polarity, 0)
        for i, m in enumerate(group):
            drain = mod_max_drain(m)
            used += matched_drain(drain) if i < slots else drain  # else unpolarised

    # 3) exilus mod (unpolarised slot -> full drain)
    if build.get("exilus"):
        used += mod_max_drain(mods_by_name[build["exilus"]])

        remaining = total_capacity - used
        return {
        "total": total_capacity,
        "used": used,
        "remaining": remaining,
        "fits": remaining >= 0,
        "over_by": max(0, -remaining),   # capacity deficit, NOT a Forma count
    }


# ---------- test with the real Nidus build (no API call) ----------
if __name__ == "__main__":
    import json

    with open("data/warframe_mods.json") as f:
        mods_by_name = {m["name"]: m for m in json.load(f)}
    with open("data/warframes.json") as f:
        frame = next(fr for fr in json.load(f) if fr["name"] == "Nidus Prime")

    # the build advisor.py produced earlier
    build = {
        "aura": "Steel Charge",
        "exilus": "Handspring",
        "mods": ["Archon Vitality", "Adaptation", "Steel Fiber", "Parasitic Vitality",
                 "Abundant Mutation", "Rage", "Streamline", "Continuity"],
    }

    result = compute_capacity(frame, build, mods_by_name)
    print(f"Frame: {frame['name']}  aura slot polarity: {frame.get('aura')}  "
          f"innate polarities: {frame.get('polarities')}")
    print(f"Capacity: {result['used']}/{result['total']} used "
          f"({result['remaining']} remaining)")
    print("Fits!" if result["fits"] else f"Over by {result["over_by"]} capacity — Forma required.")