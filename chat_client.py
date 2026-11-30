"""
chat_client.py
Modul 7: Server Multi-Client (Threading/Multiplexing)
Client chat yang kompatibel dengan chat_server_basic.py,
chat_server_multiclient.py, dan chat_server_select.py.
"""

import socket
import threading
import sys

# Baca konfigurasi host dan port dari argumen command-line (jika disediakan)
HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 5050

# Event untuk memberi tahu thread penerima dan loop utama saat harus berhenti
berhenti = threading.Event()


def terima_pesan(sock):
    """
    Fungsi worker yang dijalankan pada thread terpisah (daemon) untuk menerima
    pesan dari server secara asinkron dan menampilkannya di terminal.
    """
    while not berhenti.is_set():
        try:
            data = sock.recv(1024)
            # Jika data b'', server telah menutup koneksi
            if not data:
                if not berhenti.is_set():
                    print("\n\n[Pemberitahuan] Koneksi ke server terputus. Tekan Enter untuk keluar.", flush=True)
                    berhenti.set()
                break

            # Tampilkan pesan yang diterima dari server
            print(data.decode("utf-8", errors="replace"), end="", flush=True)

        except OSError:
            # Terjadi jika socket lokal ditutup saat aplikasi sedang menunggu recv
            if not berhenti.is_set():
                print("\n\n[Pemberitahuan] Koneksi ke server terputus. Tekan Enter untuk keluar.", flush=True)
                berhenti.set()
            break


def main():
    """
    Fungsi utama client chat: meminta nickname, menghubungkan ke server,
    memulai thread penerima pesan, dan membaca input keyboard dari pengguna.
    """
    # Minta input Nickname dari pengguna (default: 'anonim')
    try:
        nick = input("Nickname: ").strip()
    except (KeyboardInterrupt, EOFError):
        print("\n[Dibatalkan] Keluar dari program.")
        sys.exit(0)

    if not nick:
        nick = "anonim"

    # Buat socket TCP client
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # Sambungkan ke server (tangani jika server belum menyala dengan pesan yang ramah dan rapi)
    try:
        sock.connect((HOST, PORT))
    except (ConnectionRefusedError, OSError):
        print("\n" + "=" * 60)
        print("               INFORMASI KONEKSI CHAT")
        print("=" * 60)
        print(f" Maaf {nick}, server chat di {HOST}:{PORT} belum aktif.")
        print("-" * 60)
        print(" Petunjuk:")
        print(" 1. Buka jendela Terminal baru.")
        print(" 2. Jalankan server chat terlebih dahulu:")
        print("    $ python3 chat_server_multiclient.py")
        print("    (atau: python3 chat_server_basic.py)")
        print(f" 3. Setelah server berjalan, silakan jalankan kembali client ini.")
        print("=" * 60 + "\n")
        sys.exit(1)

    print("\n" + "=" * 55)
    print(f"  Selamat Datang di Chat Room, {nick}!")
    print(f"  Terhubung ke Server: {HOST}:{PORT}")
    print("  (Ketik '/bantuan' untuk melihat daftar perintah)")
    print("=" * 55 + "\n")

    # Jalankan thread penerima pesan dari server
    t_terima = threading.Thread(target=terima_pesan, args=(sock,), daemon=True)
    t_terima.start()

    # Kirim pesan notifikasi bergabung ke server
    try:
        sock.sendall(f"*** {nick} bergabung ***\n".encode("utf-8"))
    except OSError:
        print("[Pemberitahuan] Gagal mengirim status bergabung ke server.")
        berhenti.set()

    # Loop utama untuk membaca input dari pengguna
    try:
        while not berhenti.is_set():
            try:
                pesan = input()
            except (KeyboardInterrupt, EOFError):
                # Pengguna menekan Ctrl+C atau mengirim EOF
                print("\n[*] Menutup sesi chat...")
                break

            # Jika koneksi terputus saat menunggu input, akhiri loop
            if berhenti.is_set():
                break

            # Jika pengguna mengetik perintah '/keluar'
            if pesan.strip() == "/keluar":
                break

            # Jika pengguna meminta bantuan secara lokal
            if pesan.strip() in ("/bantuan", "/help"):
                print("\n" + "=" * 55)
                print("               PANDUAN PERINTAH CHAT")
                print("=" * 55)
                print(" • /online              : Melihat daftar pengguna aktif")
                print(" • /pm <nama> <pesan>   : Mengirim pesan pribadi (direct message)")
                print(" • /bantuan             : Menampilkan panduan bantuan ini")
                print(" • /keluar              : Keluar dari sesi obrolan")
                print("=" * 55 + "\n")
                continue

            # Jika pengguna mengirim perintah lain (misal /pm atau /online)
            if pesan.strip().startswith("/"):
                try:
                    sock.sendall(f"{pesan.strip()}\n".encode("utf-8"))
                except OSError:
                    print("[Pemberitahuan] Pesan gagal terkirim karena koneksi terputus.")
                    break
                continue

            # Kirim pesan umum (broadcast) dengan format nama pengirim
            if pesan:
                try:
                    sock.sendall(f"[{nick}] {pesan}\n".encode("utf-8"))
                except OSError:
                    print("[Pemberitahuan] Pesan gagal terkirim karena koneksi terputus.")
                    break

    finally:
        # Kirim notifikasi keluar ke server jika socket masih terbuka
        try:
            sock.sendall(f"*** {nick} keluar ***\n".encode("utf-8"))
        except OSError:
            pass

        # Shutdown komunikasi socket dua arah
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

        # Aktifkan flag berhenti dan tutup socket client
        berhenti.set()
        try:
            sock.close()
        except OSError:
            pass

        print("[*] Anda telah keluar dari chat room. Sampai jumpa!")


if __name__ == "__main__":
    main()
