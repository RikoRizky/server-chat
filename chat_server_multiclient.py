"""
chat_server_multiclient.py
Modul 7: Server Multi-Client (Threading/Multiplexing)
Versi final threading dengan integrasi lengkap Latihan 1, 2, dan 3:
- Latihan 1: Graceful Shutdown (menutup seluruh koneksi client saat Ctrl+C)
- Latihan 2: Broadcast pesan peringatan "[SERVER] Server akan dimatikan" sebelum socket ditutup
- Latihan 3: Pencatatan riwayat aktivitas ke 'log_chat.txt' secara thread-safe
"""

import socket
import threading
import signal
import sys
from datetime import datetime

# Konfigurasi alamat host dan port
HOST = "0.0.0.0"
PORT = 5050

# List untuk menyimpan seluruh koneksi socket client yang aktif
clients = []

# Dictionary untuk memetakan socket koneksi ke nickname client (conn -> nick)
client_nicks = {}

# Lock untuk sinkronisasi akses ke shared resource (list clients & dict client_nicks)
lock = threading.Lock()

# Lock khusus untuk penulisan ke file log_chat.txt agar thread-safe
lock_log = threading.Lock()

# Variabel global untuk instance socket server agar dapat diakses oleh handler sinyal
server = None


def catat_log(pesan):
    """
    Latihan 3: Mencatat aktivitas chat server ke file 'log_chat.txt'
    dengan format timestamp [YYYY-MM-DD HH:MM:SS].
    Dilindungi dengan lock agar aman saat diakses bersamaan oleh berbagai thread.
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    baris_log = f"[{timestamp}] {pesan}\n"

    with lock_log:  # LOCK
        try:
            with open("log_chat.txt", "a", encoding="utf-8") as f:
                f.write(baris_log)
        except OSError as e:
            print(f"[!] Gagal menulis log: {e}")


def broadcast(data, pengirim):
    """
    Mengirimkan pesan (data) ke seluruh client yang terhubung kecuali si pengirim.
    Socket yang gagal dikirimi data (misal client crash) dicatat ke list 'mati'
    dan dihapus secara aman di dalam blok lock.
    """
    # Salin daftar client di dalam lock agar thread-safe saat membaca list
    with lock:  # LOCK
        daftar = list(clients)

    mati = []
    # Kirim data ke setiap client selain pengirim di luar lock
    for c in daftar:
        if c is not pengirim:
            try:
                c.sendall(data)
            except (BrokenPipeError, ConnectionResetError, OSError):
                mati.append(c)

    # Hapus dan tutup seluruh socket yang bermasalah di dalam lock
    if mati:
        with lock:  # LOCK
            for c in mati:
                if c in clients:
                    clients.remove(c)
                client_nicks.pop(c, None)
                try:
                    c.close()
                except OSError:
                    pass


def tangani_client(conn, addr):
    """
    Fungsi worker yang dijalankan pada thread terpisah untuk setiap client.
    Menangani:
    - Pendaftaran dan sinkronisasi nickname client.
    - FITUR 1: Cek daftar pengguna online secara real-time (/online / /users).
    - FITUR 2: Pesan pribadi / Direct Message (/pm <nama> <pesan>).
    - Menu bantuan (/bantuan) dan keluar (/keluar).
    - Distribusi pesan umum via broadcast ke seluruh client.
    - Pencatatan log aktivitas secara thread-safe (Latihan 3).
    """
    # Daftarkan koneksi client baru dengan nickname awal berbasis port
    nick_awal = f"User_{addr[1]}"
    with lock:  # LOCK
        clients.append(conn)
        client_nicks[conn] = nick_awal
        total = len(clients)

    pesan_gabung = f"[+] {addr} bergabung. Total client: {total}"
    print(pesan_gabung)
    catat_log(f"Client bergabung: {addr}. Total client aktif: {total}")

    try:
        # Loop utama membaca data pesan dari client
        while True:
            try:
                data = conn.recv(1024)
            except ConnectionResetError:
                # Terjadi jika client menutup aplikasi secara mendadak / force close
                break

            # Jika data kosong (b''), tandanya client menutup koneksi (EOF)
            if not data:
                break

            teks = data.decode("utf-8", errors="replace").strip()

            # Tangani handshake awal saat client mengirim '*** {nick} bergabung ***'
            if teks.startswith("***") and "bergabung ***" in teks:
                bagian_join = teks.split()
                if len(bagian_join) >= 3:
                    nama_baru = bagian_join[1]
                    with lock:  # LOCK
                        client_nicks[conn] = nama_baru
                    catat_log(f"Client {addr} terdaftar dengan nickname: '{nama_baru}'")
                broadcast(data, conn)
                continue

            # Tangani status pamit saat client keluar
            if teks.startswith("***") and "keluar ***" in teks:
                broadcast(data, conn)
                continue

            # Ekstraksi perintah '/' baik mentah maupun terbungkus nama [Nama] /cmd
            cmd = None
            if teks.startswith("/"):
                cmd = teks
            elif teks.startswith("[") and "] /" in teks:
                idx = teks.find("] /")
                cmd = teks[idx + 2:].strip()

            if cmd:
                # ============================================================
                # FITUR 2: Cek Daftar Pengguna Online Real-Time (/online / /users)
                # ============================================================
                if cmd.lower() in ("/online", "/users", "/siapa"):
                    with lock:  # LOCK
                        daftar_nama = [client_nicks.get(c, "anonim") for c in clients]
                    daftar_str = ", ".join(daftar_nama)
                    balasan = f"[SERVER] Pengguna online ({len(daftar_nama)}): {daftar_str}\n"
                    try:
                        conn.sendall(balasan.encode("utf-8"))
                        with lock:  # LOCK
                            peminta = client_nicks.get(conn, "anonim")
                        catat_log(f"Permintaan /online dari {peminta} ({addr})")
                    except OSError:
                        pass
                    continue

                # ============================================================
                # FITUR 1: Pesan Pribadi / Direct Message (/pm <target> <pesan>)
                # ============================================================
                elif cmd.lower().startswith("/pm ") or cmd.lower().startswith("/w "):
                    parts = cmd.split(maxsplit=2)
                    if len(parts) < 3:
                        conn.sendall("[SERVER] Format salah! Gunakan: /pm <nickname> <pesan>\n".encode("utf-8"))
                        continue

                    target_nama = parts[1].strip()
                    isi_pm = parts[2].strip()

                    target_conn = None
                    target_nama_asli = target_nama
                    with lock:  # LOCK
                        pengirim_nama = client_nicks.get(conn, "anonim")
                        for c in clients:
                            n = client_nicks.get(c, "")
                            if n.lower() == target_nama.lower():
                                target_conn = c
                                target_nama_asli = n
                                break

                    if target_conn is None:
                        pesan_tak_ada = f"[SERVER] Pengguna '{target_nama}' tidak ditemukan atau sedang offline.\n"
                        try:
                            conn.sendall(pesan_tak_ada.encode("utf-8"))
                        except OSError:
                            pass
                    elif target_conn is conn:
                        try:
                            conn.sendall("[SERVER] Anda tidak dapat mengirim pesan pribadi ke diri sendiri.\n".encode("utf-8"))
                        except OSError:
                            pass
                    else:
                        pesan_ke_target = f"[Bisikan dari {pengirim_nama}] {isi_pm}\n"
                        pesan_ke_pengirim = f"[Bisikan ke {target_nama_asli}] {isi_pm}\n"
                        try:
                            target_conn.sendall(pesan_ke_target.encode("utf-8"))
                            conn.sendall(pesan_ke_pengirim.encode("utf-8"))
                            catat_log(f"[PM] {pengirim_nama} -> {target_nama_asli}: {isi_pm}")
                        except OSError:
                            try:
                                conn.sendall(f"[SERVER] Gagal mengirim pesan ke '{target_nama_asli}' (koneksi terputus).\n".encode("utf-8"))
                            except OSError:
                                pass
                    continue

                # ============================================================
                # Menu Bantuan Perintah (/bantuan / /help)
                # ============================================================
                elif cmd.lower() in ("/bantuan", "/help"):
                    teks_bantuan = (
                        "\n" + "=" * 55 + "\n"
                        "               DAFTAR PERINTAH CHAT\n"
                        + "=" * 55 + "\n"
                        " • /online              : Melihat siapa saja yang sedang online\n"
                        " • /pm <nama> <pesan>   : Mengirim pesan pribadi (direct message)\n"
                        " • /bantuan             : Menampilkan daftar perintah ini\n"
                        " • /keluar              : Keluar dari ruang obrolan\n"
                        + "=" * 55 + "\n\n"
                    )
                    try:
                        conn.sendall(teks_bantuan.encode("utf-8"))
                    except OSError:
                        pass
                    continue

            # Jika bukan perintah khusus, teruskan pesan ke client lain via broadcast
            broadcast(data, conn)

    finally:
        # Bersihkan socket client dan nickname saat koneksi terputus
        with lock:  # LOCK
            nick_keluar = client_nicks.pop(conn, str(addr))
            if conn in clients:
                clients.remove(conn)
            total = len(clients)

        try:
            conn.close()
        except OSError:
            pass

        pesan_keluar = f"[-] {addr} ({nick_keluar}) keluar. Total client: {total}"
        print(pesan_keluar)
        catat_log(f"Client keluar/terputus: {addr} ({nick_keluar}). Total client aktif: {total}")


def matikan_server_dengan_rapi(signum, frame):
    """
    Latihan 1 & 2: Graceful Shutdown handler saat menerima sinyal SIGINT (Ctrl+C).
    1. Memberi tahu seluruh client aktif dengan pesan broadcast '[SERVER] Server akan dimatikan'.
    2. Menutup seluruh socket client yang aktif di dalam lock.
    3. Menutup socket server utama.
    4. Mencatat ke file log dan keluar dengan status 0.
    """
    print("\n[!] Sinyal berhenti diterima, menutup seluruh koneksi client...")
    catat_log("Server menerima sinyal berhenti (SIGINT). Memulai proses shutdown...")

    # Latihan 2: Kirim pesan pemberitahuan ke semua client aktif sebelum ditutup
    pesan_peringatan = "[SERVER] Server akan dimatikan\n".encode("utf-8")
    with lock:  # LOCK
        daftar_client = list(clients)

    for c in daftar_client:
        try:
            c.sendall(pesan_peringatan)
        except OSError:
            pass

    # Latihan 1: Tutup seluruh socket client secara rapi
    with lock:  # LOCK
        for c in clients:
            try:
                c.close()
            except OSError:
                pass
        clients.clear()
        client_nicks.clear()

    # Tutup socket server utama
    global server
    if server:
        try:
            server.close()
        except OSError:
            pass

    catat_log("Seluruh koneksi client dan socket server telah ditutup. Server berhenti.")
    print("[*] Seluruh koneksi telah dibersihkan dengan rapi. Server berhenti.")
    sys.exit(0)


def main():
    """
    Fungsi utama untuk memulai socket server multiclient, memasang signal handler,
    dan menerima koneksi client baru secara paralel menggunakan thread.
    """
    global server

    # Latihan 1: Daftarkan handler sinyal SIGINT (Ctrl+C) untuk graceful shutdown
    signal.signal(signal.SIGINT, matikan_server_dengan_rapi)

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Izinkan penggunaan ulang alamat port (SO_REUSEADDR)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind((HOST, PORT))
    except OSError as e:
        if e.errno == 48 or "Address already in use" in str(e):
            print("\n" + "=" * 60)
            print(f"  ⚠️  PORT {PORT} SEDANG DIGUNAKAN")
            print("=" * 60)
            print(f"  Port {PORT} saat ini masih digunakan oleh proses lain.")
            print("  Jalankan perintah berikut di Terminal macOS untuk membebaskannya:")
            print(f"    lsof -ti :{PORT} | xargs kill -9")
            print("  Setelah itu, jalankan kembali server ini.")
            print("=" * 60 + "\n")
            sys.exit(1)
        raise
    server.listen()
    # Berikan timeout 1.0 detik agar loop accept dapat merespons sinyal sistem secara berkala
    server.settimeout(1.0)

    pesan_mulai = f"[*] Chat Server Multi-Client berjalan di {HOST}:{PORT}"
    print(pesan_mulai)
    print("[*] Mode: Threading + Graceful Shutdown + Logging ke log_chat.txt")
    print("[*] Tekan Ctrl+C untuk mematikan server dengan rapi.\n")

    # Latihan 3: Catat waktu mulai server ke file log
    catat_log(f"Server dimulai di {HOST}:{PORT}")

    try:
        while True:
            try:
                conn, addr = server.accept()
            except socket.timeout:
                continue

            # Jalankan worker penanganan client pada thread terpisah (daemon=True)
            t = threading.Thread(target=tangani_client, args=(conn, addr), daemon=True)
            t.start()

    except KeyboardInterrupt:
        # Fallback tambahan jika KeyboardInterrupt tertangkap sebelum signal handler dijalankan
        matikan_server_dengan_rapi(None, None)


if __name__ == "__main__":
    main()
