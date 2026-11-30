# Praktikum Modul 7: Server Multi-Client (Threading / Multiplexing)
## Studi Kasus: Aplikasi Chat Server

Repositori ini berisi implementasi lengkap Python 3 untuk praktikum **Modul 7: Server Multi-Client**, mencakup arsitektur multi-threading (dengan sinkronisasi Lock), graceful shutdown, broadcast penutupan, pencatatan log aktivitas, hingga pembanding I/O Multiplexing single-thread menggunakan `select`.

Semua program dibuat murni menggunakan modul bawaan Python (`socket`, `threading`, `select`, `sys`, `signal`, `datetime`) tanpa dependensi pihak ketiga, sehingga dapat berjalan langsung di **macOS**, **Linux**, dan **Windows**.

---

## 📁 Daftar File Proyek

| No | Nama File | Deskripsi |
|---|---|---|
| 1 | `chat_server_basic.py` | Server multi-threading dasar **tanpa graceful shutdown**. Digunakan sebagai pembanding pada pengujian Latihan 1. |
| 2 | `chat_server_multiclient.py` | Server multi-threading final dengan fitur lengkap: **Latihan 1 (Graceful Shutdown)**, **Latihan 2 (Broadcast Penutupan Server)**, dan **Latihan 3 (Logging ke `log_chat.txt`)**. |
| 3 | `chat_client.py` | Program client chat interaktif berbasis terminal (daemon thread receiver) yang kompatibel dengan seluruh versi server di atas. |
| 4 | `chat_server_select.py` | Versi pembanding menggunakan **I/O Multiplexing (`select.select`)** pada **1 thread tunggal** (tanpa threading dan tanpa `Lock`). |
| 5 | `log_chat.txt` | Berkas log teks otomatis yang mencatat riwayat client bergabung, keluar, dan siklus hidup server lengkap dengan timestamp. |

---

## 🚀 Panduan Menjalankan dan Menguji Praktikum

Buka aplikasi **Terminal** di macOS / Linux (atau Command Prompt / PowerShell di Windows).

Pastikan Anda berada di direktori proyek:
```bash
cd "/Users/rikorizky/aplikasi chat server"
```

---

### 1. Langkah 4: Menjalankan Chat Server Dasar
Jalankan server dasar pada Terminal 1:
```bash
python3 chat_server_basic.py
```
*Output yang diharapkan:*
```text
[*] Chat Server Basic berjalan di 0.0.0.0:5050
[*] Menunggu koneksi client... (Tekan Ctrl+C untuk berhenti)
```

---

### 2. Langkah 5: Menjalankan Client Chat (Multi-Client)
Buka tab atau jendela Terminal baru untuk setiap client.

**Terminal 2 (Client 1 - Budi):**
```bash
python3 chat_client.py 127.0.0.1 5050
```
- Masukkan nickname saat diminta: `Budi`

**Terminal 3 (Client 2 - Ani):**
```bash
python3 chat_client.py 127.0.0.1 5050
```
- Masukkan nickname saat diminta: `Ani`

Pada sisi server, Anda akan melihat log koneksi:
```text
[+] ('127.0.0.1', 54321) bergabung. Total client: 1
[+] ('127.0.0.1', 54322) bergabung. Total client: 2
```

---

### 3. Langkah 6: Menguji Pertukaran Pesan (Broadcast)
- Di terminal **Budi**, ketik: `Halo semua, selamat pagi!` lalu tekan **Enter**.
- Di terminal **Ani**, pesan akan langsung muncul:
  ```text
  [Budi] Halo semua, selamat pagi!
  ```
- Di terminal **Ani**, balas: `Halo Budi!`.
- Pesan balasan akan muncul di terminal **Budi**.
- Untuk keluar dari chat, ketik `/keluar` atau tekan `Ctrl+C` pada terminal client.

---

### 4. Langkah 8: Menguji Koneksi Antar-Laptop / Jaringan Lokal (`<IP_server>`)

Agar client dari laptop atau komputer lain dalam satu jaringan Wi-Fi/LAN dapat terhubung:

1. **Cari IP Address server di macOS:**
   Jalankan perintah ini di laptop server:
   ```bash
   ipconfig getifaddr en0
   ```
   *(Atau gunakan `ifconfig` / periksa di System Settings > Wi-Fi > Details. Contoh IP: `192.168.1.15`)*

2. **Jalankan server di laptop server:**
   ```bash
   python3 chat_server_multiclient.py
   ```
   *(Server mendengarkan di `0.0.0.0:5050`, artinya menerima koneksi dari semua interface jaringan).*

3. **Jalankan client di laptop lain:**
   Ganti `<IP_server>` dengan alamat IP laptop server (misal `192.168.1.15`):
   ```bash
   python3 chat_client.py 192.168.1.15 5050
   ```
   *Pastikan firewall di laptop server mengizinkan koneksi port masuk 5050.*

---

### 5. Latihan 1: Menguji Graceful Shutdown
Bandingkan perilaku saat server dimatikan menggunakan `Ctrl+C`:

- **Uji `chat_server_basic.py` (Tanpa Graceful Shutdown):**
  1. Jalankan `python3 chat_server_basic.py`.
  2. Hubungkan 2 client.
  3. Tekan `Ctrl+C` pada server. Server langsung terhenti tanpa membersihkan koneksi client dengan rapi.
- **Uji `chat_server_multiclient.py` (Dengan Graceful Shutdown):**
  1. Jalankan `python3 chat_server_multiclient.py`.
  2. Hubungkan 2 client.
  3. Tekan `Ctrl+C` pada server. Sinyal `SIGINT` ditangkap:
     ```text
     [!] Sinyal berhenti diterima, menutup seluruh koneksi client...
     [*] Seluruh koneksi telah dibersihkan dengan rapi. Server berhenti.
     ```
  4. Semua socket client ditutup dengan aman menggunakan blok `with lock:`.

---

### 6. Latihan 2: Memverifikasi Pesan Broadcast Penutupan
Saat `chat_server_multiclient.py` dimatikan dengan `Ctrl+C`, periksa layar terminal pada seluruh client aktif.
Sebelum socket terputus, client akan menerima pesan:
```text
[SERVER] Server akan dimatikan

[!] Koneksi ke server terputus. Tekan Enter untuk keluar.
```
Ini memastikan client mengetahui alasan pemutusan koneksi secara informatif.

---

### 7. Latihan 3: Memeriksa Berkas Riwayat `log_chat.txt`
Seluruh aktivitas penting dicatat ke dalam berkas `log_chat.txt` secara thread-safe menggunakan lock.

Untuk memeriksa isi log di terminal macOS / Linux:
```bash
cat log_chat.txt
```
*Contoh isi berkas `log_chat.txt`:*
```text
[2026-11-23 14:55:01] Server dimulai di 0.0.0.0:5050
[2026-11-23 14:55:10] Client bergabung: ('127.0.0.1', 58120). Total client aktif: 1
[2026-11-23 14:55:15] Client bergabung: ('127.0.0.1', 58121). Total client aktif: 2
[2026-11-23 14:56:02] Client keluar/terputus: ('127.0.0.1', 58120). Total client aktif: 1
[2026-11-23 14:56:30] Server menerima sinyal berhenti (SIGINT). Memulai proses shutdown...
[2026-11-23 14:56:30] Seluruh koneksi client dan socket server telah ditutup. Server berhenti.
```

---

### 8. Tambahan Pembanding: Menjalankan Server I/O Multiplexing (`select`)
Jalankan server berbasis event loop single-thread:
```bash
python3 chat_server_select.py
```
- Hubungkan beberapa client menggunakan `python3 chat_client.py 127.0.0.1 5050`.
- **Analisis Pembelajaran:**
  - `chat_server_multiclient.py` membuat **1 thread baru untuk setiap client**. Memerlukan `threading.Lock()` (`# LOCK`) agar tidak terjadi *race condition* saat memodifikasi `clients`.
  - `chat_server_select.py` hanya menggunakan **1 proses dan 1 thread tunggal**, memantau puluhan/ratusan koneksi I/O sekaligus via `select.select()`. Tidak memerlukan lock karena eksekusi dilakukan secara serial non-blocking.

---

### 9. Fitur Baru: Private Messaging & Daftar Pengguna Online

Server multi-client dan client kini telah dilengkapi 2 fitur tingkat lanjut:

#### A. Fitur 1: Private Message / Bisikan (`/pm <nama_tujuan> <pesan>`)
Mengirim pesan rahasia secara personal hanya ke satu pengguna tanpa di-broadcast ke publik:
- **Di terminal Budi:**
  ```text
  /pm Ani Halo Ani, ini pesan rahasia kita berdua!
  ```
- **Tampilan di terminal Budi (Pengirim):**
  ```text
  [Bisikan ke Ani] Halo Ani, ini pesan rahasia kita berdua!
  ```
- **Tampilan di terminal Ani (Penerima):**
  ```text
  [Bisikan dari Budi] Halo Ani, ini pesan rahasia kita berdua!
  ```
- **Jika pengguna tujuan tidak ada / offline:**
  ```text
  [SERVER] Pengguna 'Caca' tidak ditemukan atau sedang offline.
  ```

#### B. Fitur 2: Cek Daftar Pengguna Online (`/online` atau `/users`)
Melihat siapa saja yang saat ini sedang aktif di dalam server:
- **Ketik di client:**
  ```text
  /online
  ```
- **Output dari server:**
  ```text
  [SERVER] Pengguna online (3): Budi, Ani, Riko
  ```

#### C. Menu Bantuan (`/bantuan`) & Keluar (`/keluar`)
- `/bantuan` atau `/help`: Menampilkan ringkasan seluruh perintah yang tersedia di ruang chat.
- `/keluar`: Menutup koneksi dan keluar dari sesi obrolan secara rapi (atau tekan `Ctrl+C`).
