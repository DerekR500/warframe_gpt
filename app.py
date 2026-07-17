"""
app.py — the Flask web app that ties the three modules together.

Route "/"       -> shows the build form (frame dropdown, tier, goal)
Route "/build"  -> runs filter -> get_build -> compute_capacity, shows result
"""

import json
from flask import Flask, render_template, request

from tier_filter import filter_mods_by_tier, EXILUS_UNLOCKED
from advisor import get_build
from capacity import compute_capacity

app = Flask(__name__)

# --- load data ONCE at startup (not per request) ---
with open("data/warframes.json") as f:
    FRAMES = json.load(f)
with open("data/warframe_mods.json") as f:
    ALL_MODS = json.load(f)

FRAMES_BY_NAME = {fr["name"]: fr for fr in FRAMES}   # lookup by name
MODS_BY_NAME = {m["name"]: m for m in ALL_MODS}      # lookup by name
FRAME_NAMES = sorted(FRAMES_BY_NAME)                 # dropdown options
TIERS = ["beginner", "intermediate", "expert"]


def mod_card(name):
    """Build the display info for one mod pick."""
    m = MODS_BY_NAME[name]
    base = m.get("baseDrain") or 0
    rank = m.get("fusionLimit") or 0
    return {
        "name": name,
        "polarity": (m.get("polarity") or "").lower(),   # for the color class
        "drain": abs(base) + rank,                       # magnitude (auras negative)
        "effect": m.get("effect", ""),
    }


@app.route("/")
def home():
    # show the empty form
    return render_template("index.html", frames=FRAME_NAMES, tiers=TIERS)


@app.route("/build", methods=["POST"])
def build():
    frame_name = request.form.get("frame")
    tier = request.form.get("tier")
    goal = request.form.get("goal", "").strip()

    # validate the submission before doing any work
    if frame_name not in FRAMES_BY_NAME or tier not in EXILUS_UNLOCKED or not goal:
        return render_template("index.html", frames=FRAME_NAMES, tiers=TIERS,
                               error="Pick a frame and tier, and describe your build goal.")

    frame = FRAMES_BY_NAME[frame_name]
    pool = filter_mods_by_tier(ALL_MODS, tier)          # tier candidate pool

    try:
        result = get_build(frame, pool, goal, EXILUS_UNLOCKED[tier])  # the AI call
    except Exception:
        # never show a raw stack trace to a visitor
        return render_template("index.html", frames=FRAME_NAMES, tiers=TIERS,
                               error="The build service had trouble. Please try again.")

    cap = compute_capacity(frame, result, MODS_BY_NAME)  # deterministic math
    aura = mod_card(result["aura"])
    mods = [mod_card(n) for n in result["mods"]]
    exilus = mod_card(result["exilus"]) if result.get("exilus") else None

    return render_template("result.html", frame=frame, tier=tier,
                           aura=aura, mods=mods, exilus=exilus,
                           cap=cap, reasoning=result.get("reasoning", ""))


if __name__ == "__main__":
    app.run(debug=True)   # local dev server at http://localhost:5000