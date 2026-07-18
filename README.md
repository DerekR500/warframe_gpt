# WarframeGPT — AI Warframe Build Advisor

A deployed web app that recommends *Warframe* mod builds using an LLM, grounded in real game data. Pick a frame, choose an experience tier (Beginner, Intermediate, Expert), describe the build you want in plain language (e.g. I just want to survive Steel Path), and the app returns an arsenal-style loadout — an aura, eight mods, an exilus mod, a live mod-capacity readout, and the reasoning behind the picks.

**Live demo:** [https://warframegpt.onrender.com](https://warframegpt.onrender.com)

> Note: the demo runs on Render's free tier, which sleeps after inactivity — the first request after idle can take ~30–50 seconds to wake.

## Here is an example of the results for an Intermediate level Nidus Prime build. 
<img width="1105" height="871" alt="image" src="https://github.com/user-attachments/assets/bac393cd-11d5-455e-bb96-d15babeb1934" />


---

## What it does

The user selects a Warframe (121 available), an experience tier (beginner / intermediate / expert), and types a build goal like *"tanky survivability build for Steel Path endurance."* The app assembles a candidate mod pool appropriate to that tier, asks an LLM to select the best mods for the stated goal, validates every pick against real game data (via WarframeStatus API), and computes the resulting mod capacity deterministically before rendering the build.

## Architecture

The app is built around one core principle: **the LLM makes semantic choices; Python enforces correctness.** The model is preferred to be used for mod selection given a prompt, and Python is used to verify legitimacy and prevent hallucinations.

The pipeline has four stages:

**1. Data layer (`build_data.py`).** Fetches all frames and mods from the public [warframestat.us](https://warframestat.us) API once, locally, then filters to the 454 Warframe-equippable mods (out of ~1,800 total), trims each record to the handful of fields the app actually needs, and commits the resulting JSON to the repo. The deployed app reads these local files. This ensures the program does not depend on the external API being up at runtime.

**2. Tier filter (`tier_filter.py`).** Maps each experience tier to a candidate mod pool by *unlocking special categories* rather than capping by rarity. Beginners get base mods only; intermediate players unlock Primed, Umbral, Corrupted, Nightmare, Arbitration, Lua, and augment mods; experts additionally get Archon mods. Categories the API doesn't label are detected via curated name-sets, validated against the data at load time.

**3. AI call (`advisor.py`).** Builds a prompt from the frame's stats and polarities, the tier's candidate pool, and the user's goal, then calls Claude (Haiku) and requires a structured JSON response. Every returned mod name is validated against the candidate pool; on any hallucinated or miscounted pick, the app re-prompts the model with the specific errors and retries. Nothing that fails validation ever reaches the user.

**4. Capacity math (`capacity.py`).** Computes total mod capacity and drain deterministically from Warframe's real polarity rules: matching polarities halve a mod's cost (rounded up), auras add capacity (doubled on a matching slot), and regular mods are optimally matched to the frame's innate polarities. If a build exceeds capacity, the app says so honestly ("Forma required") rather than hiding it.

`app.py` (Flask) ties these together: one route serves the form, one runs `filter → get_build → compute_capacity` and renders the arsenal-style result. Deployed on Render with `gunicorn`; the Anthropic API key is injected as an environment variable, never committed.

## Technical challenges

### 1. Making an LLM's output reliable enough to compute on

An LLM asked to "pick 10 mods" will confidently invent mods that don't exist, return the wrong count, or place a weapon mod on a Warframe. Any of these would corrupt the downstream capacity math. The solution is a validation-and-retry loop: the model is constrained to a pre-filtered candidate list, forced to emit structured JSON, and every field is checked in Python — names must exist in the pool, counts must be exact, the exilus slot must be empty when the tier hasn't unlocked it, and no mod may repeat. On failure, the model is re-prompted with the exact problems and given another attempt. This turns a probabilistic text generator into a component whose output is safe to do arithmetic on, and it's what lets the deterministic capacity calculation trust its inputs.

### 2. The data schema didn't match the data

The community API's documented behavior repeatedly disagreed with what it actually returned, and each mismatch silently produced wrong results until the real payload was measured:

- The `only=` and `filter=` query parameters are advertised but **silently ignored** — the endpoint returns every mod with every field regardless. All filtering and trimming had to move into Python.
- The `isAugment` field is `true` on **every single mod**, making it useless as a discriminator for augment mods (mods that boost a specific warframe's specific ability). They are instead detected by `compatName` (a specific frame name vs. the generic `"WARFRAME"`).
- Aura mods store `baseDrain` as a **negative** number (they add capacity instead of draining it), which quietly corrupted the capacity math until the drain magnitude was taken as an absolute value.

## Documented simplifications

These are deliberate MVP scoping decisions:

- **All mods are assumed to be at max rank.** Real players sometimes under-rank mods to fit a build; the app doesn't model that, so its capacity figure is an upper bound and will sometimes report a build as needing Forma when a human could squeeze it in.
- **Capacity uses the frame's innate polarities only** (no assumed Forma), with mods optimally placed. A frame is assumed to have an Orokin Reactor (base capacity 60).
- The app does not compute a minimum-Forma count for over-capacity builds — it reports the capacity deficit and leaves optimal Forma placement as future work.

## Tech stack

Python · Flask · Anthropic API (Claude Haiku) · warframestat.us (WFCD) game data · deployed on Render with gunicorn.

## Running locally

```bash
python -m venv venv
venv\Scripts\Activate.ps1        # Windows PowerShell (use source venv/bin/activate on macOS/Linux)
pip install -r requirements.txt

# add your key to a .env file:
#   ANTHROPIC_API_KEY=sk-ant-...

python build_data.py             # one-time: fetch + filter + commit game data to data/
python app.py                    # serves http://localhost:5000
```

## Future work

- Weapon builds (currently frame-only).
- Minimum-Forma solver for over-capacity builds.
- Acquisition-source filtering refinements for the beginner tier.
- Providing stat changes for each Warframe/weapon attribute.
