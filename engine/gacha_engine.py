"""gacha_engine.py - glue between the web app and the two C++ gacha engines.
 
Usage from your routes:
    from gacha_engine import pull, get_player, GachaError
    results = pull("alice", "character", 10, featured="Character SSR 3")   # list of dicts, see _resolve()
    (featured = the rate-up item the player picked; leave it out to reuse their last pick / the default)
 
Compile the engines next to this file first:
    g++ -O2 -o gacha_weapon gacha_weapon.cpp      (Windows: gacha_weapon.exe)
    g++ -O2 -o gacha_char   gacha_char.cpp        (Windows: gacha_char.exe)
 
What the engines print, and what this module turns it into:
    "SSR 1"  -> the banner's rate-up item
    "SSR 0"  -> one of the OTHER 14 SSR items (uniform)
    "SR 0"   -> one of the 10 SR items (uniform)
    "R 0"    -> one of the 5 R items (uniform)
"""
import json
import os
import secrets
import subprocess
import threading
from pathlib import Path
 
BASE = Path(__file__).resolve().parent
DATA_FILE = BASE / "data" / "players.json"
EXE_SUFFIX = ".exe" if os.name == "nt" else ""
ALLOWED_COUNTS = (1, 10)
 
 
# ----------------------------------------------------------------------------
# Catalog: 15 SSR / 10 SR / 5 R per type. Replace the placeholders with your
# real item ids (keep them stable: they are the keys in the saved inventory).
# ----------------------------------------------------------------------------
def _names(prefix, n):
    return [f"{prefix} {i}" for i in range(1, n + 1)]
 
 
CATALOG = {
    "character": {"SSR": _names("Character SSR", 5), "SR": _names("Character SR", 5), "R": _names("Character R", 5)},
    "weapon":    {"SSR": _names("Weapon SSR", 3),    "SR": _names("Weapon SR", 3),    "R": _names("Weapon R", 3)},
}

# "fields" = the state numbers each engine reads and prints, IN ORDER, with their
# valid (min, max). Keep these in sync with the C++ constants (HARD_PITY etc.).
BANNERS = {
    "character": {
        "exe": "gacha_char",
        "fields": {"pity": (0, 199)},                                   # HARD_PITY 200 - 1
        "featured": CATALOG["character"]["SSR"][0],                     # DEFAULT rate-up (until the player picks one)
    },
    "weapon": {
        "exe": "gacha_weapon",
        "fields": {"pity": (0, 79), "pity_sr": (0, 9), "guaranteed": (0, 1)},   # HARD_PITY 80, SR_PITY 10
        "featured": CATALOG["weapon"]["SSR"][0],                        # DEFAULT rate-up (until the player picks one)
    },
}
 
EXPECTED_COUNTS = {"character": [5, 5, 5], "weapon": [3, 3, 3]}   # SSR, SR, R

for _b, _cat in CATALOG.items():
    assert [len(_cat[r]) for r in ("SSR", "SR", "R")] == EXPECTED_COUNTS[_b], f"{_b}: need {EXPECTED_COUNTS[_b]} SSR/SR/R"
    assert BANNERS[_b]["featured"] in _cat["SSR"], f"{_b}: featured item must be one of the SSR items"
 
class GachaError(Exception):
    """Bad request or engine problem. Safe to show .args[0] to the user."""
 
 
# ----------------------------------------------------------------------------
# Validation (done here so bad input never reaches the C++ side)
# ----------------------------------------------------------------------------
def _validate_request(user, banner, count):
    if not isinstance(user, str) or not user.strip() or len(user) > 64:
        raise GachaError("invalid user")
    if banner not in BANNERS:
        raise GachaError("unknown banner")
    if type(count) is not int or count not in ALLOWED_COUNTS:   # type() check: True/1.0 are not ints here
        raise GachaError("count must be 1 or 10")
 
 
def _validate_featured(banner, featured):
    if featured is not None and featured not in CATALOG[banner]["SSR"]:
        raise GachaError("that item can't be the rate-up for this banner")
 
 
def _state_ok(banner, state):
    fields = BANNERS[banner]["fields"]
    return (isinstance(state, dict) and set(state) == set(fields) and
            all(type(state[k]) is int and lo <= state[k] <= hi for k, (lo, hi) in fields.items()))
 
 
# ----------------------------------------------------------------------------
# JSON storage
# ----------------------------------------------------------------------------
_lock = threading.Lock()   # one pull at a time (enough for a single-process localhost server)
 
 
def _new_player():
    return {
        "state": {b: {f: 0 for f in cfg["fields"]} for b, cfg in BANNERS.items()},
        "inventory": {b: {} for b in BANNERS},
        "featured": {b: cfg["featured"] for b, cfg in BANNERS.items()},   # the player's chosen rate-up per banner
    }
 
 
def _load():
    if not DATA_FILE.exists():
        return {"players": {}}
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)
 
 
def _save(data):
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_FILE.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, DATA_FILE)      # atomic: a crash can't leave a half-written file
 
 
# ----------------------------------------------------------------------------
# Engine call + output parsing
# ----------------------------------------------------------------------------
def _run_engine(banner, state, count):
    cfg = BANNERS[banner]
    fields = list(cfg["fields"])
    stdin = " ".join(str(state[f]) for f in fields) + f" {count}\n"
    exe = BASE / (cfg["exe"] + EXE_SUFFIX)
    try:
        proc = subprocess.run([str(exe)], input=stdin, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GachaError(f"engine failed to run: {e}")
    if proc.returncode != 0:
        raise GachaError(f"engine error: {proc.stderr.strip() or proc.returncode}")
 
    lines = proc.stdout.strip().splitlines()
    if len(lines) != 1 + count:
        raise GachaError("engine returned an unexpected number of lines")
 
    # line 1 = new state, in the same order as `fields`
    try:
        new_vals = [int(x) for x in lines[0].split()]
    except ValueError:
        raise GachaError("engine returned a bad state line")
    if len(new_vals) != len(fields):
        raise GachaError("engine returned a bad state line")
    new_state = dict(zip(fields, new_vals))
    if not _state_ok(banner, new_state):
        raise GachaError("engine returned an out-of-range state")
 
    # remaining lines = one pull each: "<RARITY> <featured 0/1>"
    pulls = []
    for line in lines[1:]:
        parts = line.split()
        if len(parts) != 2 or parts[0] not in ("SSR", "SR", "R") or parts[1] not in ("0", "1"):
            raise GachaError("engine returned a bad pull line")
        if parts[1] == "1" and parts[0] != "SSR":
            raise GachaError("engine returned a featured non-SSR")
        pulls.append((parts[0], parts[1] == "1"))
    return new_state, pulls
 
 
def _resolve(banner, rarity, featured, top):
    """Turn ("SSR", True) into an actual item. `top` = the rate-up item the player chose."""
    pool = CATALOG[banner]
    if rarity == "SSR":
        item = top if featured else secrets.choice([i for i in pool["SSR"] if i != top])   # the other 14
    else:
        item = secrets.choice(pool[rarity])                                                 # 10 SR / 5 R
    return {"rarity": rarity, "item": item, "featured": featured}
 
 
# ----------------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------------
def pull(user, banner, count, featured=None):
    """Do a 1- or 10-pull for `user` on `banner`. Returns a list of
    {"rarity": "SSR"|"SR"|"R", "item": <id>, "featured": bool}. Saves state + inventory.
    `featured` = the SSR the player wants as rate-up. None -> their last pick (or the default).
    Pity belongs to the banner, not the item, so switching the pick keeps pity and the 50/50 flag."""
    _validate_request(user, banner, count)
    _validate_featured(banner, featured)
    with _lock:                                   # read -> run -> write must not interleave
        data = _load()
        player = data["players"].setdefault(user, _new_player())
        state = player["state"][banner]
        saved = player.setdefault("featured", {}).get(banner)
        top = featured or (saved if saved in CATALOG[banner]["SSR"] else BANNERS[banner]["featured"])
        if not _state_ok(banner, state):
            raise GachaError("saved state is corrupt")
        new_state, raw = _run_engine(banner, state, count)
        results = [_resolve(banner, r, f, top) for r, f in raw]
        player["state"][banner] = new_state       # only touched after everything above succeeded
        player["featured"][banner] = top
        inv = player["inventory"][banner]
        for res in results:
            inv[res["item"]] = inv.get(res["item"], 0) + 1
        _save(data)
    return results
 
 
def get_player(user):
    """Saved state + inventory for a user (a fresh one if they have never pulled)."""
    if not isinstance(user, str) or not user.strip():
        raise GachaError("invalid user")
    with _lock:
        return _load()["players"].get(user) or _new_player()
 
 
if __name__ == "__main__":
    for b in BANNERS:
        for res in pull("demo", b, 10, featured=CATALOG[b]["SSR"][2]):
            print(b.ljust(9), res["rarity"].ljust(3), "*" if res["featured"] else " ", res["item"])
    print(json.dumps(get_player("demo")["state"]))
 