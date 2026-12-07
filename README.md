# Praktikum Network Programming: Aplikasi Desktop Chat TCP (GUI Tkinter & CLI)

Proyek ini merupakan pengembangan aplikasi **Chat TCP Multi-Client** dari versi terminal (CLI) menjadi **Aplikasi Desktop GUI berbasis Tkinter** sesuai spesifikasi **Slide 3–8 Praktikum Network Programming**, menggunakan **100% pustaka standar Python 3** (`socket`, `threading`, `queue`, `tkinter`, `datetime`, `pathlib`, `unittest`) tanpa dependensi pihak ketiga.

---

## 🏗️ Arsitektur & Pembagian Modul

### A. Aplikasi Desktop GUI (Versi Utama — Slide 3–8)
| File | Peran & Tanggung Jawab |
|---|---|
| `chat_core.py` | **Modul Inti Transport TCP** (terpisah 100% dari GUI). Berisi framing `wire()` & `lines_from()`, kelas `ChatServer` (RLock, Queue event, `/online`, `/pm`, logging ke `log_chat.txt`, graceful shutdown), serta kelas `ChatConnection` (background worker client non-blocking). |
| `ui_common.py` | **Tema & Helper Bersama**. Mengatur gaya `ttk` modern (`setup()`), helper widget read-only `append()`, validasi ketat port `port_number()`, dan direktori penyimpanan `data_dir()`. |
| `chat_server_desktop.py` | **GUI Dashboard Server (`ServerApp`)**. Menampilkan kontrol `Bind address` & `Port TCP`, 3 kartu ringkasan (`STATUS SERVER`, `CLIENT AKTIF`, `PORT TCP`), tabel client terhubung, panel log aktivitas, tombol ekspor `.txt`, serta polling event-driven `after(60, ...)`. |
| `chat_client_desktop.py` | **GUI Ruang Percakapan Client (`ClientApp`)**. Dilengkapi koneksi server, indikator status, area chat ber-timestamp dengan pewarnaan tag, kolom **Pencarian Riwayat**, **Sidebar Pengguna Online** real-time (klik ganda untuk `/pm`), dan ekspor riwayat `.txt`. |
| `test_chat.py` | **Pengujian Otomatis Kriteria Slide 8 (`unittest`)**: 3 client bertukar pesan + `/online` + `/pm`, 1 client keluar, graceful stop server, serta validasi port salah & port tanpa server. |
| `test_gui.py` | **Pengujian Integrasi Ringan UI**: Menguji `ui_common`, instansiasi `ServerApp` & `ClientApp`, validasi port UI, dan polling antrean event (otomatis skip jika headless). |

### B. Arsip Versi Terminal (CLI)
File CLI dari modul sebelumnya tetap dipertahankan sebagai arsip referensi:
- `chat_server_basic.py` — Server multi-threading dasar tanpa graceful shutdown.
- `chat_server_multiclient.py` — Server multi-threading CLI lengkap (`/online`, `/pm`, graceful shutdown, `log_chat.txt`).
- `chat_server_select.py` — Server pembanding I/O Multiplexing single-thread (`select`).
- `chat_client.py` — Client chat berbasis terminal.

---

## 🚀 Cara Menjalankan Aplikasi Desktop (GUI) di macOS / Windows / Linux

Pastikan Anda berada di direktori proyek:
```bash
cd "/Users/rikorizky/aplikasi chat server"
```

### 1. Menjalankan Server GUI (Dashboard Server)
```bash
python3 chat_server_desktop.py
```
1. Biarkan `Bind address` = `0.0.0.0` dan `Port TCP` = `5050` (atau ubah sesuai kebutuhan).
2. Klik tombol **Start server** — kartu status akan berubah menjadi **ONLINE** berwarna hijau.

### 2. Menjalankan Client GUI (Buka beberapa jendela untuk simulasi multi-client)
```bash
python3 chat_client_desktop.py
```
1. Masukkan `Alamat server` = `127.0.0.1` (jika di laptop yang sama), `Port` = `5050`, dan `Nickname` (misal: `Budi`, `Ani`, `Caca`).
2. Klik **Hubungkan**.

### 3. Koneksi Antar-Laptop dalam 1 Jaringan Wi-Fi / LAN
1. Cek IP Address laptop server di macOS:
   ```bash
   ipconfig getifaddr en0
   ```
   *(Contoh hasil: `192.168.1.15`)*
2. Jalankan `python3 chat_server_desktop.py` di laptop server (bind `0.0.0.0`, port `5050`).
3. Pada laptop lain, jalankan `python3 chat_client_desktop.py`, lalu isi `Alamat server` dengan IP tersebut (`192.168.1.15`).

---

## ✨ Panduan Fitur Tambahan (Slide 8)

1. **Sidebar Pengguna Online Real-Time:**
   - Daftar pengguna yang aktif di server muncul otomatis di panel kanan jendela client.
   - Klik ganda nama pengguna di daftar (atau pilih lalu klik **Kirim PM (`/pm`)**) untuk langsung mengisi format `/pm <nama> ` di kotak pesan.
2. **Pesan Pribadi / Bisikan (`/pm <nama> <pesan>`):**
   - Ketik `/pm Ani Halo rahasia` untuk mengirim pesan personal hanya ke `Ani`. Pesan ditampilkan mencolok dengan warna ungu (`[Bisikan dari/ke ...]`) dan tidak diterima oleh client lain.
3. **Pencarian Riwayat Chat:**
   - Ketik kata kunci pada kolom **Cari riwayat** di baris utilitas client untuk memfilter dan menyorot (*highlight*) pesan yang relevan secara real-time.
4. **Ekspor Log & Riwayat:**
   - Server mencatat seluruh aktivitas otomatis ke `log_chat.txt` dan menyediakan tombol **Ekspor log**.
   - Client menyediakan tombol **Simpan riwayat** untuk menyimpan percakapan ke berkas `.txt`.

---

## 🧪 Menjalankan Pengujian Otomatis (`unittest`)

Jalankan seluruh unit & integration test (Kriteria Slide 8 + UI):
```bash
python3 -m unittest test_chat.py test_gui.py -v
```

Untuk cek sintaks seluruh modul Python:
```bash
python3 -m py_compile chat_core.py ui_common.py chat_server_desktop.py chat_client_desktop.py test_chat.py test_gui.py
```
