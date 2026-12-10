project-task-archive

Tugas DDP1 Kelompok K15

Aplikasi to-do list di terminal. Menyelesaikan to-do memberi tiket gacha (low = 1, medium = 2, high = 3). 1 tiket = 1 pull, jadi 10-pull butuh 10 tiket.

Cara menjalankan

Diperlukan Python 3 dan compiler C++ (g++). File gacha_char.cpp dan gacha_weapon.cpp dikompilasi otomatis saat pertama kali dijalankan.

python terminal_only/main.py
Nama user
Saat program dibuka, kamu diminta mengetik nama. Nama itu adalah akun pemain (tidak ada password).
Nama harus sama persis setiap kali masuk: huruf besar/kecil dibedakan (Bob dan bob adalah dua akun berbeda). Spasi di awal/akhir diabaikan.
Nama tidak boleh kosong dan maksimal 64 karakter.
Nama baru otomatis membuat akun baru dengan 0 tiket. Kalau salah ketik, data lama tidak hilang: pilih menu "Ganti user" dan ketik nama yang benar.
Data tiap user (tiket, pity, inventori, to-do) tersimpan terpisah di folder data/.