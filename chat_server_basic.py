"""
chat_server_basic.py
Modul 7: Server Multi-Client (Threading/Multiplexing)
Versi dasar threading TANPA graceful shutdown (khusus pengujian Latihan 1).
"""

import socket
import threading
import sys

# Konfigurasi alamat dan port server
HOST = "0.0.0.0"
PORT = 5050

# List untuk menyimpan seluruh koneksi socket client yang aktif
clients = []

# Lock untuk sinkronisasi akses ke shared resource (list clients) antar-thread
lock = threading.Lock()


def broadcast(data, pengirim):
    """
    Mengirimkan pesan (data) ke seluruh client yang terhubung kecuali si pengirim.
    Socket yang gagal dikirimi data (misal client crash) akan dicatat ke list 'mati'
    dan dibersihkan dari daftar client.
    """
    # Salin daftar client di dalam lock agar thread-safe saat membaca list
    with lock:  # LOCK
        daftar = list(clients)

    # Kirim data ke setiap client selain pengirim di luar lock
    # Hal ini mencegah lock tertahan lama jika pengiriman jaringan mengalami latensi
    mati = []
    for c in daftar:
        if c is not pengirim:
            try:
                c.sendall(data)
            except (BrokenPipeError, ConnectionResetError, OSError):
                # Catat socket yang bermasalah untuk dihapus nanti
                mati.append(c)

    # Hapus dan tutup seluruh socket yang bermasalah di dalam lock
    if mati:
        with lock:  # LOCK
            for c in mati:
                if c in clients:
                    clients.remove(c)
                    try:
                        c.close()
                    except OSError:
                        pass


def tangani_client(conn, addr):
    """
    Fungsi worker yang dijalankan pada thread terpisah untuk setiap client.
    Menangani penerimaan pesan dari client dan mendistribusikannya via broadcast.
    """
    # Daftarkan koneksi client baru ke dalam list clients
    with lock:  # LOCK
        clients.append(conn)
        total = len(clients)

    print(f"[+] {addr} bergabung. Total client: {total}")

    try:
        # Loop utama membaca data pesan dari client
        while True:
            try:
                data = conn.recv(1024)
            except ConnectionResetError:
                # Terjadi jika client menutup aplikasi secara paksa
                break

            # Jika data kosong (b''), tandanya client menutup koneksi (EOF)
            if not data:
                break

            # Teruskan pesan ke client lain
            broadcast(data, conn)

    finally:
        # Bersihkan socket client saat koneksi terputus
        with lock:  # LOCK
            if conn in clients:
                clients.remove(conn)
            total = len(clients)

        try:
            conn.close()
        except OSError:
            pass

        print(f"[-] {addr} keluar. Total client: {total}")


def main():
    """
    Fungsi utama untuk menginisialisasi socket server dan menerima koneksi masuk.
    Versi basic ini tidak memiliki graceful shutdown (saat Ctrl+C, socket client
    tidak ditutup secara rapi).
    """
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Izinkan penggunaan ulang alamat port dengan cepat (menghindari TIME_WAIT)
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
    # Berikan timeout pada accept() agar loop tidak memblokir sinyal sistem secara permanen
    server.settimeout(1.0)

    print(f"[*] Chat Server Basic berjalan di {HOST}:{PORT}")
    print("[*] Menunggu koneksi client... (Tekan Ctrl+C untuk berhenti)")

    try:
        while True:
            try:
                conn, addr = server.accept()
            except socket.timeout:
                continue

            # Jalankan penanganan client baru pada thread terpisah (daemon=True)
            t = threading.Thread(target=tangani_client, args=(conn, addr), daemon=True)
            t.start()

    except KeyboardInterrupt:
        # Versi dasar: langsung keluar tanpa menutup koneksi client dengan rapi
        print("\n[!] Server dihentikan mendadak oleh user (TANPA graceful shutdown).")
    finally:
        server.close()
        print("[*] Socket server ditutup.")


if __name__ == "__main__":
    main()
