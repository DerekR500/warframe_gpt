# --- Curated name sets: categories the API schema does NOT mark ---
# (existence verified against the mod JSON by check_special_mods)
CORRUPTED = {                       # Orokin Vault mods
    "Blind Rage", "Fleeting Expertise", "Narrow Minded",
    "Overextended", "Transient Fortitude",
}
DRIFT = {                           # Lua "Drift" mods
    "Agility Drift", "Coaction Drift", "Cunning Drift", "Endurance Drift",
    "Power Drift", "Speed Drift", "Stealth Drift",
}
NIGHTMARE = {                       # Nightmare Mode dual-stat mods
    "Armored Agility", "Constitution", "Fortitude",
    "Streamlined Form", "Vigor",
}
ARBITRATION = {                     # Arbitration Honors mods
    "Adaptation", "Rolling Guard", "Preparation", "Swift Momentum",
    "Combat Discipline", "Shepherd", "Aerodynamic", "Melee Guidance",
}
AUGUR = {                           # base mods (ALL tiers) — checked, not gated
    "Augur Secrets", "Augur Message", "Augur Reach", "Augur Accord",
}

# every curated name, for the load-time existence check
ALL_CURATED = CORRUPTED | DRIFT | NIGHTMARE | ARBITRATION | AUGUR

# --- Which special categories each tier EXCLUDES ---
TIER_EXCLUDES = {
    "beginner": {"primed", "umbral", "archon", "augment",
                 "drift", "corrupted", "nightmare", "arbitration"},
    "intermediate": {"archon"},     # everything but Archon
    "expert": set(),                # everything unlocked
}

# beginner hasn't unlocked the exilus slot; others have
EXILUS_UNLOCKED = {"beginner": False, "intermediate": True, "expert": True}


def mod_categories(mod):
    name = mod.get("name", "")
    cats = set()
    if name.startswith("Primed "):   cats.add("primed")
    if name.startswith("Umbral "):   cats.add("umbral")
    if "Archon" in name:             cats.add("archon")
    if mod.get("compatName") != "WARFRAME":  cats.add("augment")
    if name in DRIFT:                cats.add("drift")
    if name in CORRUPTED:            cats.add("corrupted")
    if name in NIGHTMARE:            cats.add("nightmare")
    if name in ARBITRATION:          cats.add("arbitration")
    return cats


def filter_mods_by_tier(mods, tier):
    """Return the candidate mod pool available at `tier`."""
    excluded = TIER_EXCLUDES[tier]
    exilus_ok = EXILUS_UNLOCKED[tier]
    pool = []
    for mod in mods:
        cats = mod_categories(mod)
        if cats & excluded:                    # any excluded category -> skip
            continue
        if tier == "beginner" and mod.get("rarity") == "Legendary":
            continue                           # beginner backstop: no Legendary
        if not exilus_ok and mod.get("isExilus", False):
            continue                           # no exilus slot -> drop exilus mods
        pool.append(mod)
    return pool


def check_special_mods(mods):
    """Warn if any curated name is missing from the data — a typo or a mod
    filtered out earlier would silently break tier gating."""
    names = {m.get("name") for m in mods}
    missing = sorted(n for n in ALL_CURATED if n not in names)
    if missing:
        print(f"WARNING: {len(missing)} curated mods NOT in data: {missing}")
    else:
        print("All curated special mods found in data. Good.")
    return missing


# --- quick self-test: run `python tier_filter.py` ---
if __name__ == "__main__":
    import json
    with open("data/warframe_mods.json") as f:
        mods = json.load(f)

    check_special_mods(mods)                    # verify curated names exist

    # probe mods that should flip in/out across tiers
    probes = ["Vitality", "Blind Rage", "Umbral Intensify",
              "Archon Vitality", "Power Drift", "Augur Secrets"]
    for tier in ["beginner", "intermediate", "expert"]:
        pool = filter_mods_by_tier(mods, tier)
        pool_names = {m["name"] for m in pool}
        print(f"\n{tier}: {len(pool)} mods  (exilus slot: {EXILUS_UNLOCKED[tier]})")
        for p in probes:
            print(f"   {'in ' if p in pool_names else 'out'} {p}")