"""main.py - menu terminal: to-do list yang memberi tiket gacha.

Struktur folder:
    main.py
    gacha/gacha_engine.py (+ gacha_char.cpp, gacha_weapon.cpp)
    todo_logic/todos.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "gacha"))
sys.path.insert(0, os.path.join(ROOT, "todo_logic"))

from gacha_engine import CATALOG, GachaError, get_player, pull  # noqa: E402
from todos import (TodoError, add_todo, complete_todo, delete_todo,  # noqa: E402
                   format_todos, list_todos)

BANNER_KEYS = {"c": "character", "w": "weapon"}
RARITY_ORDER = ("SSR", "SR", "R")
RARITY_OF = {item: r for pools in CATALOG.values() for r, items in pools.items() for item in items}

# Batas pity untuk tampilan saja (harus sama dengan HARD_PITY di file C++).
HARD_PITY = {"character": 200, "weapon": 80}


# --- Helper input/tampilan ---------------------------------------------------
def ask(prompt):
    return input(prompt).strip()


def ask_user():
    while True:
        name = ask("Nama user: ")
        if not name:
            print("Nama tidak boleh kosong.")
        elif len(name) > 64:
            print("Nama maksimal 64 karakter.")
        else:
            return name


def ask_banner(allow_skip=False):
    hint = "[c] character  [w] weapon" + ("  [Enter] simpan tiket saja" if allow_skip else "")
    while True:
        choice = ask(f"Banner? {hint}: ").lower()
        if allow_skip and choice == "":
            return None
        if choice in BANNER_KEYS:
            return BANNER_KEYS[choice]
        print("Pilihan tidak valid.")


def print_pulls(results):
    for r in results:
        star = "*" if r["featured"] else " "
        print(f"  {r['rarity']:<3} {star} {r['item']}")
    counts = {k: sum(1 for r in results if r["rarity"] == k) for k in RARITY_ORDER}
    print("  Ringkasan: " + ", ".join(f"{counts[k]} {k}" for k in RARITY_ORDER))


def tickets_of(user):
    return get_player(user)["tickets"]


# --- Menu --------------------------------------------------------------------
def menu_add(user):
    title = ask("Judul to-do: ")
    priority = ask("Prioritas [low/medium/high] (Enter = low): ") or "low"
    todo = add_todo(user, title, priority)
    print(f"Ditambahkan: #{todo['id']} {todo['title']} ({todo['priority']})")


def menu_list(user):
    print(format_todos(list_todos(user)))


def menu_complete(user):
    pending = list_todos(user, "pending")
    if not pending:
        print("Tidak ada to-do yang belum selesai.")
        return
    print(format_todos(pending))
    todo_id = ask("ID to-do yang selesai: ")
    banner = ask_banner(allow_skip=True)
    result = complete_todo(user, todo_id, banner)
    print(f"Selesai! Reward: +{result['reward']} tiket.")
    if result["pulls"]:
        print("Hasil gacha:")
        print_pulls(result["pulls"])
    if result["pull_error"]:
        print(f"Gacha gagal: {result['pull_error']} (tiket tetap aman di akunmu)")
    print(f"Sisa tiket: {tickets_of(user)}")


def menu_delete(user):
    print(format_todos(list_todos(user)))
    todo = delete_todo(user, ask("ID to-do yang dihapus: "))
    print(f"Dihapus: #{todo['id']} {todo['title']}")


def menu_gacha(user):
    print(f"Tiket kamu: {tickets_of(user)} (1 tiket = 1 pull)")
    banner = ask_banner()
    count = ask("Jumlah pull [1/10]: ")
    if count not in ("1", "10"):
        print("Jumlah harus 1 atau 10.")
        return
    results = pull(user, banner, int(count))
    print_pulls(results)
    print(f"Sisa tiket: {tickets_of(user)}")


def menu_inventory(user):
    player = get_player(user)
    print(f"Tiket: {player['tickets']}")
    for banner in CATALOG:
        st = player["state"][banner]
        line = f"Pity {banner}: {st['pity']}/{HARD_PITY[banner]}"
        if banner == "weapon":
            line += "  (SSR berikutnya pasti rate-up)" if st["guaranteed"] else ""
        print(line)
    for banner in CATALOG:
        inv = player["inventory"][banner]
        print(f"\nInventori {banner}:" + ("" if inv else " (kosong)"))
        for rarity in RARITY_ORDER:
            items = sorted((i, n) for i, n in inv.items() if RARITY_OF.get(i) == rarity)
            for item, n in items:
                print(f"  {rarity:<3} {item} x{n}")


MENU = (
    ("1", "Tambah to-do", menu_add),
    ("2", "Daftar to-do", menu_list),
    ("3", "Selesaikan to-do (dapat tiket)", menu_complete),
    ("4", "Hapus to-do", menu_delete),
    ("5", "Gacha", menu_gacha),
    ("6", "Inventori & pity", menu_inventory),
)


def main():
    print("=== Task Archive ===")
    user = ask_user()
    while True:
        try:
            print(f"\n--- {user} | tiket: {tickets_of(user)} ---")
        except GachaError as e:
            print(f"\n--- {user} | tiket: ? ({e}) ---")
        for key, label, _ in MENU:
            print(f"{key}. {label}")
        print("7. Ganti user")
        print("0. Keluar")
        choice = ask("Pilih: ")

        if choice == "0":
            print("Sampai jumpa!")
            return
        if choice == "7":
            user = ask_user()
            continue
        action = next((fn for key, _, fn in MENU if key == choice), None)
        if action is None:
            print("Pilihan tidak valid.")
            continue
        try:
            action(user)
        except (TodoError, GachaError) as e:
            print(f"Error: {e}")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nSampai jumpa!")
