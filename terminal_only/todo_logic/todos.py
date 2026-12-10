"""todos.py - logika to-do list (add, complete, delete, list).
"""
 
import json
import os
import sys
from datetime import datetime
 
# --- Integrasi dengan gacha_engine -------------------------------------------
def _fake_grant_tickets(user, n):
    print(f"[FAKE] grant_tickets({user!r}, {n})")
    return n
 
 
def _fake_pull(user, banner, count):
    print(f"[FAKE] pull({user!r}, {banner!r}, {count})")
    return [{"rarity": "R", "item": "Fake Item", "featured": False}
            for _ in range(count)]
 
 
try:
    from gacha_engine import grant_tickets, pull, GachaError
except ImportError:
    # Fallback palsu HANYA kalau diminta eksplisit (set TODOS_FAKE=1). Kalau tidak,
    # gagal impor harus langsung terlihat, bukan diam-diam memberi tiket palsu
    # (misalnya gacha_engine.py versi lama yang belum punya grant_tickets).
    if os.environ.get("TODOS_FAKE") != "1":
        raise
    print("[PERINGATAN] gacha_engine tidak bisa diimpor: memakai grant_tickets/pull "
          "PALSU. Tiket tidak benar-benar ditambahkan.", file=sys.stderr)
 
    class GachaError(Exception):
        pass
 
    grant_tickets = _fake_grant_tickets
    pull = _fake_pull
 
BANNERS = ("character", "weapon")
 
# Folder data/ berada di sebelah todos.py (dibuat otomatis kalau belum ada),
# jadi lokasinya tetap sama walaupun program dijalankan dari folder lain.
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
TODO_FILE = os.path.join(DATA_DIR, "todos.json")
 
# Prioritas -> jumlah tiket reward
REWARDS = {"low": 1, "medium": 2, "high": 3}
 
MAX_USER_LEN = 64
MAX_TITLE_LEN = 200
 
 
class TodoError(Exception):
    """Error untuk input salah / to-do tidak ditemukan. Aman ditampilkan ke user."""
 
 
# --- Penyimpanan -------------------------------------------------------------
def _load():
    if not os.path.exists(TODO_FILE):
        return {"next_id": 1, "todos": []}
    try:
        with open(TODO_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError:
        raise TodoError("File todos.json rusak. Perbaiki atau hapus file tersebut.")
    if not isinstance(data, dict) or not isinstance(data.get("todos", []), list):
        raise TodoError("File todos.json rusak. Perbaiki atau hapus file tersebut.")
    data.setdefault("next_id", 1)
    data.setdefault("todos", [])
    return data
 
 
def _save(data):
    # Tulis ke file sementara dulu, lalu ganti: mencegah file rusak kalau crash.
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = TODO_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, TODO_FILE)
 
 
def _check_user(user):
    if not isinstance(user, str) or not user.strip():
        raise TodoError("Nama user tidak boleh kosong.")
    user = user.strip()
    if len(user) > MAX_USER_LEN:
        raise TodoError(f"Nama user maksimal {MAX_USER_LEN} karakter.")
    return user
 
 
def _check_id(todo_id):
    # str() dulu supaya True, 2.7, dan "abc" ditolak (int(True) = 1 dan int(2.7) = 2
    # akan lolos tanpa ini).
    try:
        return int(str(todo_id).strip())
    except ValueError:
        raise TodoError("ID to-do harus berupa angka.")
 
 
def _find(data, user, todo_id):
    """Cari to-do milik user tertentu (user tidak bisa menyentuh to-do orang lain)."""
    for t in data["todos"]:
        if t["id"] == todo_id and t["user"] == user:
            return t
    raise TodoError(f"To-do dengan ID {todo_id} tidak ditemukan.")
 
 
# --- Fungsi utama ------------------------------------------------------------
def add_todo(user, title, priority="low"):
    """Tambah to-do baru. Mengembalikan dict to-do."""
    user = _check_user(user)
    title = (title or "").strip()
    if not title:
        raise TodoError("Judul to-do tidak boleh kosong.")
    if len(title) > MAX_TITLE_LEN:
        raise TodoError(f"Judul maksimal {MAX_TITLE_LEN} karakter.")
    priority = (priority or "").strip().lower()
    if priority not in REWARDS:
        raise TodoError("Prioritas harus: low, medium, atau high.")
 
    data = _load()
    todo = {
        "id": data["next_id"],  # counter naik terus, ID tidak pernah dipakai ulang
        "user": user,
        "title": title,
        "priority": priority,
        "done": False,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "completed_at": None,
    }
    data["next_id"] += 1
    data["todos"].append(todo)
    _save(data)
    return todo
 
 
def complete_todo(user, todo_id, banner=None):
    """Tandai selesai dan beri tiket (hanya sekali).
 
    Kalau banner diisi ("character" atau "weapon"), tiket reward LANGSUNG dipakai
    untuk gacha (1 tiket = 1 pull) di banner itu. Kalau banner=None, tiket hanya
    ditambahkan dan bisa dipakai nanti.
 
    Mengembalikan dict: {"reward": jumlah tiket, "pulls": list hasil pull,
    "pull_error": pesan error atau None}.
    """
    user = _check_user(user)
    todo_id = _check_id(todo_id)
    if banner is not None and banner not in BANNERS:
        raise TodoError("Banner harus: character atau weapon.")
 
    data = _load()
    todo = _find(data, user, todo_id)
    if todo["done"]:
        raise TodoError("To-do ini sudah selesai sebelumnya (reward tidak diberikan lagi).")
 
    reward = REWARDS[todo["priority"]]
 
    # Simpan status done DULU, baru beri tiket. Jadi kalau program mati di tengah,
    # tiket tidak bisa diklaim dua kali.
    todo["done"] = True
    todo["completed_at"] = datetime.now().isoformat(timespec="seconds")
    _save(data)
 
    try:
        grant_tickets(user, reward)
    except Exception:
        # Pemberian tiket gagal -> kembalikan status supaya bisa dicoba lagi.
        todo["done"] = False
        todo["completed_at"] = None
        _save(data)
        raise
 
    result = {"reward": reward, "pulls": [], "pull_error": None}
 
    # Langsung gacha dengan tiket reward. Kalau gagal, status done TIDAK dibatalkan:
    # tiket tetap aman di akun dan bisa dipakai manual lewat pull().
    if banner is not None:
        try:
            for _ in range(reward):
                result["pulls"].extend(pull(user, banner, 1))
        except GachaError as e:
            result["pull_error"] = str(e)
    return result
 
 
def delete_todo(user, todo_id):
    """Hapus to-do (selesai atau belum). Tidak memberi tiket."""
    user = _check_user(user)
    todo_id = _check_id(todo_id)
 
    data = _load()
    todo = _find(data, user, todo_id)
    data["todos"].remove(todo)
    _save(data)
    return todo
 
 
def list_todos(user, status="all"):
    """Daftar to-do milik user. status: 'all', 'pending', atau 'done'."""
    user = _check_user(user)
    if status not in ("all", "pending", "done"):
        raise TodoError("Status harus: all, pending, atau done.")
 
    todos = [t for t in _load()["todos"] if t["user"] == user]
    if status == "pending":
        todos = [t for t in todos if not t["done"]]
    elif status == "done":
        todos = [t for t in todos if t["done"]]
    return todos
 
 
def format_todos(todos):
    """Ubah daftar to-do jadi teks rapi untuk ditampilkan di terminal."""
    if not todos:
        return "(belum ada to-do)"
    lines = []
    for t in todos:
        mark = "[x]" if t["done"] else "[ ]"
        lines.append(
            f"{mark} #{t['id']:<3} {t['title']}  "
            f"({t['priority']}, +{REWARDS[t['priority']]} tiket)"
        )
    return "\n".join(lines)
 
 
# --- Test sendiri ------------------------------------------------------------
# Selalu memakai gacha palsu dan folder sementara, jadi tidak menyentuh
# data/todos.json maupun data/players.json yang asli.
if __name__ == "__main__":
    import shutil
    import tempfile
 
    grant_tickets = _fake_grant_tickets
    pull = _fake_pull
    DATA_DIR = tempfile.mkdtemp()
    TODO_FILE = os.path.join(DATA_DIR, "todos.json")
 
    try:
        u = "tester"
        a = add_todo(u, "Kerjakan laporan", "high")
        b = add_todo(u, "Beli makan", "low")
        print(format_todos(list_todos(u)))
 
        print("Hasil:", complete_todo(u, a["id"], banner="character"))
        try:
            complete_todo(u, a["id"])  # harus ditolak
        except TodoError as e:
            print("Ditolak:", e)
 
        for bad in (True, 2.7, "abc"):  # ID tidak valid harus ditolak
            try:
                delete_todo(u, bad)
            except TodoError as e:
                print(f"Ditolak ({bad!r}):", e)
 
        delete_todo(u, b["id"])
        print(format_todos(list_todos(u)))
    finally:
        shutil.rmtree(DATA_DIR, ignore_errors=True)
 