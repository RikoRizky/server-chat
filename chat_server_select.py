"""
chat_server_select.py
Modul 7: Server Multi-Client (Threading/Multiplexing)
Versi pembanding I/O Multiplexing menggunakan modul select (1 thread tunggal).
Menangani banyak client sekaligus secara asinkron tanpa threading dan tanpa Lock.
"""

import socket
import select
import sys

# Konfigurasi alamat dan port server
HOST = "0.0.0.0"
PORT = 5050


def broadcast(sockets, server, pengirim, data, alamat_client, client_nicks=None):
    """
    Mengirimkan pesan (data) ke seluruh socket client dalam list sockets
    selain socket server dan client pengirim.
    Jika terjadi error pengiriman, socket client tersebut dicatat untuk dibersihkan.
    """
    mati = []
    for s in sockets:
        if s is not server and s is not pengirim:
            try:
                s.sendall(data)
            except (BrokenPipeError, ConnectionResetError, OSError):
                mati.append(s)

    # Bersihkan socket yang bermasalah saat pengiriman broadcast
    for s in mati:
        if s in sockets:
            sockets.remove(s)
        if client_nicks is not None:
            client_nicks.pop(s, None)
        addr = alamat_client.pop(s, "Tidak diketahui")
        try:
            s.close()
        except OSError:
            pass
        print(f"[-] {addr} terputus (gagal kirim). Total client: {len(sockets) - 1}")


def main():
    """
    Fungsi utama server I/O Multiplexing menggunakan select.select().
    Berjalan pada satu thread tunggal (single-threaded event loop)
    sehingga tidak membutuhkan locking (thread-safe by design).
    Mendukung FITUR 1 (/pm) dan FITUR 2 (/online, /bantuan, /nick).
    """
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Izinkan pemakaian ulang alamat port (SO_REUSEADDR)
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
    # Atur non-blocking pada socket server agar operasi I/O tidak membekukan proses
    server.setblocking(False)

    # Inisialisasi list socket yang dipantau (dimulai dari socket server)
    sockets = [server]

    # Dictionary untuk memetakan objek socket ke tuple alamat (IP, Port) client
    alamat_client = {}

    # Dictionary untuk memetakan objek socket ke nickname client
    client_nicks = {}

    print(f"[*] Chat Server I/O Multiplexing (select) berjalan di {HOST}:{PORT}")
    print("[*] Mode: Single Thread (Tanpa Threading & Tanpa Lock)")
    print("[*] Fitur: /online (daftar user), /pm (pesan pribadi)")
    print("[*] Tekan Ctrl+C untuk mematikan server.\n")

    try:
        while True:
            # Pantau socket mana saja yang siap dibaca dengan batas timeout 1.0 detik
            siap_baca, _, _ = select.select(sockets, [], [], 1.0)

            for s in siap_baca:
                # KASUS 1: Socket server siap baca -> Ada koneksi client baru (accept)
                if s is server:
                    try:
                        conn, addr = server.accept()
                        conn.setblocking(False)
                        sockets.append(conn)
                        alamat_client[conn] = addr
                        client_nicks[conn] = f"User_{addr[1]}"
                        total = len(sockets) - 1  # Kurangi 1 karena ada socket server
                        print(f"[+] {addr} bergabung. Total client: {total}")
                    except OSError:
                        pass

                # KASUS 2: Socket client siap baca -> Ada data pesan yang dikirim client
                else:
                    try:
                        data = s.recv(1024)
                    except (ConnectionResetError, OSError):
                        data = b""

                    if data:
                        teks = data.decode("utf-8", errors="replace").strip()

                        # Handshake nama awal
                        if teks.startswith("***") and "bergabung ***" in teks:
                            parts_join = teks.split()
                            if len(parts_join) >= 3:
                                client_nicks[s] = parts_join[1]
                            broadcast(sockets, server, s, data, alamat_client, client_nicks)
                            continue

                        # Notifikasi keluar
                        if teks.startswith("***") and "keluar ***" in teks:
                            broadcast(sockets, server, s, data, alamat_client, client_nicks)
                            continue

                        # Ekstraksi perintah '/'
                        cmd = None
                        if teks.startswith("/"):
                            cmd = teks
                        elif teks.startswith("[") and "] /" in teks:
                            idx = teks.find("] /")
                            cmd = teks[idx + 2:].strip()

                        if cmd:
                            # FITUR 2: /online
                            if cmd.lower() in ("/online", "/users", "/siapa"):
                                daftar_nama = [client_nicks.get(c, "anonim") for c in sockets if c is not server]
                                balasan = f"[SERVER] Pengguna online ({len(daftar_nama)}): {', '.join(daftar_nama)}\n"
                                try:
                                    s.sendall(balasan.encode("utf-8"))
                                except OSError:
                                    pass
                                continue

                            # FITUR 1: /pm <target> <pesan>
                            elif cmd.lower().startswith("/pm ") or cmd.lower().startswith("/w "):
                                parts = cmd.split(maxsplit=2)
                                if len(parts) < 3:
                                    s.sendall("[SERVER] Format salah! Gunakan: /pm <nickname> <pesan>\n".encode("utf-8"))
                                    continue

                                target_nama = parts[1].strip()
                                isi_pm = parts[2].strip()

                                target_sock = None
                                target_nama_asli = target_nama
                                pengirim_nama = client_nicks.get(s, "anonim")

                                for c in sockets:
                                    if c is not server and client_nicks.get(c, "").lower() == target_nama.lower():
                                        target_sock = c
                                        target_nama_asli = client_nicks.get(c, "")
                                        break

                                if target_sock is None:
                                    try:
                                        s.sendall(f"[SERVER] Pengguna '{target_nama}' tidak ditemukan atau sedang offline.\n".encode("utf-8"))
                                    except OSError:
                                        pass
                                elif target_sock is s:
                                    try:
                                        s.sendall("[SERVER] Anda tidak dapat mengirim pesan pribadi ke diri sendiri.\n".encode("utf-8"))
                                    except OSError:
                                        pass
                                else:
                                    try:
                                        target_sock.sendall(f"[Bisikan dari {pengirim_nama}] {isi_pm}\n".encode("utf-8"))
                                        s.sendall(f"[Bisikan ke {target_nama_asli}] {isi_pm}\n".encode("utf-8"))
                                    except OSError:
                                        s.sendall(f"[SERVER] Gagal mengirim pesan ke '{target_nama_asli}'.\n".encode("utf-8"))
                                continue

                            # Menu Bantuan (/bantuan / /help)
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
                                    s.sendall(teks_bantuan.encode("utf-8"))
                                except OSError:
                                    pass
                                continue

                        # Teruskan pesan biasa ke semua client aktif lainnya
                        broadcast(sockets, server, s, data, alamat_client, client_nicks)
                    else:
                        # Data kosong menandakan client telah memutuskan koneksi (EOF)
                        if s in sockets:
                            sockets.remove(s)
                        nick_keluar = client_nicks.pop(s, "anonim")
                        addr = alamat_client.pop(s, "Tidak diketahui")
                        try:
                            s.close()
                        except OSError:
                            pass
                        total = len(sockets) - 1
                        print(f"[-] {addr} ({nick_keluar}) keluar. Total client: {total}")

    except KeyboardInterrupt:
        print("\n[!] Sinyal berhenti diterima (Ctrl+C). Menutup seluruh socket...")
    finally:
        # Tutup seluruh socket client dan socket server
        for s in sockets:
            try:
                s.close()
            except OSError:
                pass
        print("[*] Seluruh socket berhasil ditutup. Server select berhenti.")


if __name__ == "__main__":
    main()
