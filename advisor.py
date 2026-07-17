"""
advisor.py — the AI call: turn a frame + tier pool + build goal into a
validated set of mod picks.

Core principle: the MODEL selects mods semantically (it knows Warframe);
PYTHON validates every name against the candidate pool and re-prompts on
any hallucination. The model never invents a mod that ships to the user.
"""

import json
import anthropic                      # pip install anthropic
from dotenv import load_dotenv        # pip install python-dotenv

load_dotenv()                         # read ANTHROPIC_API_KEY from .env

MODEL = "claude-haiku-4-5-20251001"   # cheap + fast; good enough for selection


# ---------- prompt building ----------

SYSTEM_PROMPT = """You are a Warframe build expert. Given a Warframe, a list \
of candidate mods, and a build goal, you select the best mods for that goal.

A build has these slots:
- 1 AURA mod (a mod that adds capacity; every frame has this slot)
- 8 regular mods
- 1 EXILUS mod (ONLY if the exilus slot is unlocked; otherwise omit it)

Hard rules:
- Pick mods ONLY from the candidate list you are given. Use exact names.
- Never invent a mod or use one not in the list.
- No duplicate mods across all slots.
- When a stronger version of a mod exists in the candidate list (Primed/Umbral/Archon), prefer it over the base version if it serves the goal.

Respond with ONLY a JSON object, no markdown, no prose, in this shape:
{"aura": "<mod name>", "exilus": "<mod name or null>", "mods": ["<8 names>"], "reasoning": "<2-4 sentences>"}"""


def format_candidates(pool):
    """Turn the mod pool into compact lines the model can read.
    Each line: name (polarity, max drain): effect"""
    lines = []
    for m in pool:
        base = m.get("baseDrain") or 0
        rank = m.get("fusionLimit") or 0
        max_drain = base + rank                     # drain at max rank
        lines.append(
            f"- {m['name']} ({m.get('polarity')}, drain {max_drain}): {m.get('effect','')}"
        )
    return "\n".join(lines)


def build_user_message(frame, pool, goal, exilus_unlocked):
    """Assemble the user turn: goal + frame stats + slot count + candidates."""
    abilities = ", ".join(a.get("name", "") for a in frame.get("abilities", []))
    exilus_line = ("Exilus slot: UNLOCKED (include one exilus mod)."
                   if exilus_unlocked else
                   "Exilus slot: LOCKED (set exilus to null).")
    return f"""BUILD GOAL: {goal}

WARFRAME: {frame['name']}
- health {frame.get('health')}, shield {frame.get('shield')}, armor {frame.get('armor')}, energy {frame.get('power')}
- aura slot polarity: {frame.get('aura')}
- innate mod polarities: {frame.get('polarities')}
- abilities: {abilities}
- passive: {frame.get('passiveDescription')}

{exilus_line}

CANDIDATE MODS (pick only from these):
{format_candidates(pool)}"""


# ---------- response handling ----------

def parse_json(text):
    """Parse the model's text into a dict. Strips ```json fences if present.
    Returns None if it isn't valid JSON."""
    cleaned = text.strip()
    if cleaned.startswith("```"):                   # remove markdown fences
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return None


def validate_picks(data, pool_names, exilus_unlocked):
    """Return a list of problems with the model's picks (empty = valid)."""
    errors = []
    if not isinstance(data, dict):
        return ["response is not a JSON object"]

    aura = data.get("aura")
    exilus = data.get("exilus")
    mods = data.get("mods")

    if aura not in pool_names:                      # aura must be real
        errors.append(f"aura '{aura}' is not in the candidate list")

    if not isinstance(mods, list) or len(mods) != 8:
        got = len(mods) if isinstance(mods, list) else "none"
        errors.append(f"'mods' must be exactly 8 names (got {got})")
    else:
        for m in mods:                              # every regular mod real
            if m not in pool_names:
                errors.append(f"mod '{m}' is not in the candidate list")

    if exilus_unlocked:
        if exilus not in pool_names:                # exilus must be real
            errors.append(f"exilus '{exilus}' is not in the candidate list")
    elif exilus not in (None, "", "null"):          # locked -> must be null
        errors.append("exilus slot is locked; exilus must be null")

    # no repeats across all slots
    picks = [p for p in ([aura] + (mods or []) + ([exilus] if exilus else [])) if p]
    dupes = sorted({p for p in picks if picks.count(p) > 1})
    if dupes:
        errors.append(f"duplicate mods used: {dupes}")

    return errors


# ---------- the call + retry loop ----------

def get_build(frame, pool, goal, exilus_unlocked, max_retries=2):
    """Call the model, validate, and re-prompt on any invalid pick.
    Returns the validated dict, or raises if it never validates."""
    client = anthropic.Anthropic()                  # reads ANTHROPIC_API_KEY
    pool_names = {m["name"] for m in pool}
    messages = [{"role": "user",
                 "content": build_user_message(frame, pool, goal, exilus_unlocked)}]

    errors = []
    for attempt in range(max_retries + 1):
        resp = client.messages.create(
            model=MODEL,
            max_tokens=1500,                        # caps output length
            temperature=0.3,                        # low = consistent picks
            system=SYSTEM_PROMPT,
            messages=messages,
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        data = parse_json(text)
        errors = (["response was not valid JSON"] if data is None
                  else validate_picks(data, pool_names, exilus_unlocked))

        if not errors:                              # all picks valid -> done
            print(f"[valid on attempt {attempt + 1}]")
            return data

        # invalid: show the model its mistakes and try again (API is stateless,
        # so we resend the whole conversation by appending to `messages`)
        print(f"[attempt {attempt + 1} failed] {errors}")
        messages.append({"role": "assistant", "content": text})
        messages.append({"role": "user",
                         "content": "Your previous answer had these problems:\n- "
                         + "\n- ".join(errors)
                         + "\nReturn corrected JSON only, using ONLY exact names "
                           "from the candidate list."})

    raise RuntimeError(f"Model failed validation after {max_retries + 1} tries: {errors}")


# ---------- manual test ----------

if __name__ == "__main__":
    from tier_filter import filter_mods_by_tier, EXILUS_UNLOCKED

    with open("data/warframe_mods.json") as f:
        all_mods = json.load(f)
    with open("data/warframes.json") as f:
        frames = json.load(f)

    tier = "expert"
    frame = next(fr for fr in frames if fr["name"] == "Nidus Prime")
    pool = filter_mods_by_tier(all_mods, tier)
    goal = "tanky survivability build for Steel Path endurance"

    print(f"Frame: {frame['name']} | tier: {tier} | pool size: {len(pool)}\n")
    build = get_build(frame, pool, goal, EXILUS_UNLOCKED[tier])
    print(json.dumps(build, indent=2))