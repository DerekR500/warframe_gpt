"""
build_data.py  —  WarframeGPT data layer (run ONCE, locally)

What it does:
  1. Downloads all warframes and all mods from warframestat.us
  2. Prints diagnostics so we can SEE the data shape (esp. mod `type` values)
  3. Filters mods down to ones equippable on a Warframe
  4. Trims each record to just the fields the app needs
  5. Writes data/warframes.json and data/warframe_mods.json (commit these to git)

Why pre-build instead of fetching at runtime:
  The warframestat.us `only=`/`filter=` query params are silently ignored,
  so we must filter in Python anyway. Doing it once and committing the result
  means the deployed app never depends on warframestat.us being up.
"""

import json                       # read/write JSON
import os                         # make the data/ folder
from collections import Counter   # count mod types for diagnostics

import requests                   # HTTP client (pip install requests)

BASE = "https://api.warframestat.us"   # public WFCD API, no auth needed
DATA_DIR = "data"                      # where trimmed JSON gets written


def fetch(endpoint):
    """GET one endpoint and return parsed JSON (raises on HTTP error)."""
    url = f"{BASE}/{endpoint}"
    print(f"  fetching {url} ...")
    resp = requests.get(url, timeout=60)   # 60s: /mods is a big payload
    resp.raise_for_status()                # blow up loudly on 4xx/5xx
    return resp.json()


def max_rank_description(mod):
    """Return the mod's stat text at max rank, as a single string.

    levelStats is a list ordered rank 0..fusionLimit; the last entry is
    max rank. Each entry is {"stats": ["+line1", "+line2"]}. We join the
    lines. Missing/empty -> "" (never crash on absent keys)."""
    level_stats = mod.get("levelStats") or []      # absent -> empty list
    if not level_stats:
        return ""
    last = level_stats[-1]                          # max-rank entry
    lines = last.get("stats", [])                   # list of stat strings
    return " / ".join(lines)                        # e.g. "+55% Strength"


def trim_mod(mod):
    """Keep only the fields the AI + capacity math need. Uses .get() with
    defaults everywhere because the API omits optional keys entirely
    (absent key != False -> would KeyError)."""
    return {
        "name": mod.get("name"),
        "polarity": mod.get("polarity"),          # e.g. "madurai", "umbra"
        "baseDrain": mod.get("baseDrain"),        # drain at rank 0
        "fusionLimit": mod.get("fusionLimit"),    # max rank (drain = base + rank)
        "rarity": mod.get("rarity"),              # Common/Uncommon/Rare/Legendary
        "isExilus": mod.get("isExilus", False),   # goes in exilus slot?
        "isAugment": mod.get("isAugment", False), # frame-specific augment?
        "compatName": mod.get("compatName"),      # "WARFRAME" or a frame name
        "type": mod.get("type"),                  # discriminator we filter on
        "effect": max_rank_description(mod),      # human-readable max-rank stats
    }


def trim_warframe(wf):
    """Keep frame fields relevant to modding decisions + capacity."""
    abilities = wf.get("abilities") or []         # absent -> empty list
    return {
        "name": wf.get("name"),
        "health": wf.get("health"),
        "shield": wf.get("shield"),
        "armor": wf.get("armor"),
        "power": wf.get("power"),                 # base energy
        "sprintSpeed": wf.get("sprintSpeed"),
        "polarities": wf.get("polarities", []),   # innate slot polarities (multiset)
        "aura": wf.get("aura"),                   # aura slot polarity (may be None)
        "passiveDescription": wf.get("passiveDescription"),
        # trim each ability to just name + description
        "abilities": [
            {"name": a.get("name"), "description": a.get("description")}
            for a in abilities
        ],
    }


def main():
    os.makedirs(DATA_DIR, exist_ok=True)          # create data/ if missing

    print("Downloading...")
    warframes = fetch("warframes")                # all frames (+ archwing etc.)
    mods = fetch("mods")                          # ALL mods (~1400+, big)

    # ---- DIAGNOSTICS: this is the point of the first run ----
    print(f"\nRaw counts: {len(warframes)} warframe-category items, {len(mods)} mods")

    # How are mods typed? This reveals where Auras / Exilus mods live.
    type_counts = Counter(m.get("type") for m in mods)
    print("\nMod `type` breakdown (this tells us what to keep):")
    for mod_type, count in type_counts.most_common():
        # show 2 example names per type so the categories are concrete
        examples = [m.get("name") for m in mods if m.get("type") == mod_type][:2]
        print(f"  {count:>5}  {mod_type!r:<22} e.g. {examples}")

    # ---- FILTER: keep mods equippable on a Warframe ----
    # Primary discriminator is type == "Warframe Mod". If the diagnostic
    # above shows Auras under a different type, add it to KEEP_TYPES.
    KEEP_TYPES = {"Warframe Mod"}
    warframe_mods = [m for m in mods if m.get("type") in KEEP_TYPES]
    print(f"\nKept {len(warframe_mods)} mods with type in {KEEP_TYPES}")

    # Sanity peek: are Umbral / Aura mods actually in there?
    kept_names = {m.get("name") for m in warframe_mods}
    for probe in ["Umbral Intensify", "Vitality", "Growing Power", "Steel Charge"]:
        print(f"  {'FOUND ' if probe in kept_names else 'MISSING'} {probe}")

    # ---- TRIM + WRITE ----
    # Only keep the actual Warframe frames (drop Archwing/Pets/Sentinels)
    frames = [w for w in warframes if w.get("category") == "Warframes"]
    trimmed_frames = [trim_warframe(w) for w in frames]
    trimmed_mods = [trim_mod(m) for m in warframe_mods]

    frames_path = os.path.join(DATA_DIR, "warframes.json")
    mods_path = os.path.join(DATA_DIR, "warframe_mods.json")
    with open(frames_path, "w") as f:
        json.dump(trimmed_frames, f, indent=2)
    with open(mods_path, "w") as f:
        json.dump(trimmed_mods, f, indent=2)

    # Show the payload shrink: full mods JSON vs trimmed warframe-mods JSON
    full_chars = len(json.dumps(mods))
    trimmed_chars = len(json.dumps(trimmed_mods))
    print(f"\nWrote {len(trimmed_frames)} frames -> {frames_path}")
    print(f"Wrote {len(trimmed_mods)} warframe mods -> {mods_path}")
    print(f"\nPayload: full /mods = {full_chars:,} chars; "
          f"trimmed warframe mods = {trimmed_chars:,} chars "
          f"(~{full_chars // max(trimmed_chars, 1)}x smaller)")


if __name__ == "__main__":
    main()