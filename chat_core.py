"""
chat_core.py
Modul Inti Transport TCP untuk Aplikasi Desktop Chat (Terpisah dari GUI).

Berisi:
- Utilitas framing protokol berbasis baris (UTF-8 + '\\n'): wire(), lines_from()
- Kelas ChatServer: server multi-client thread-safe dengan RLock, Queue event,
  fitur /online, /pm, logging otomatis ke log_chat.txt, dan graceful shutdown.
- Kelas ChatConnection: transport worker client non-blocking berbasis Queue
  agar antarmuka GUI tidak pernah macet (freeze).
"""

import base64
from datetime import datetime
import json
from pathlib import Path
import queue
import socket
import threading
import uuid

MAX_MEDIA_BYTES = 25 * 1024 * 1024  # Batas ukuran media 25 MB

EKSTENSI_GAMBAR = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
EKSTENSI_VIDEO = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
EKSTENSI_SUARA = {".mp3", ".wav", ".m4a", ".ogg", ".aac", ".flac"}


def deteksi_jenis_media(filename: str) -> str:
    """Mendeteksi kategori media ('image', 'video', 'audio', atau 'file') dari ekstensi."""
    ext = Path(filename).suffix.lower()
    if ext in EKSTENSI_GAMBAR:
        return "image"
    if ext in EKSTENSI_VIDEO:
        return "video"
    if ext in EKSTENSI_SUARA:
        return "audio"
    return "file"


def format_ukuran(size_bytes: int) -> str:
    """Memformat ukuran byte menjadi string yang mudah dibaca (B, KB, MB)."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.1f} MB"


# ==============================================================================
# Utilitas Framing Stream TCP (UTF-8 + Newline '\n')
# ==============================================================================

def wire(text: str) -> bytes:
    """
    Mengemas string pesan menjadi byte UTF-8 berakhiran tepat satu '\\n'.
    Digunakan sebagai pembatas (delimiter) pesan pada stream TCP.
    """
    bersih = text.rstrip("\r\n")
    return (bersih + "\n").encode("utf-8")


def lines_from(buf: bytearray) -> list[str]:
    """
    Mengekstrak seluruh baris pesan utuh dari buffer bytearray stream TCP.
    - Menggabungkan potongan pesan yang datang terpecah-pecah.
    - Memisahkan beberapa pesan yang datang menempel dalam satu recv().
    Potongan pesan yang belum memiliki '\\n' tetap disimpan di dalam buf.
    """
    hasil: list[str] = []
    while True:
        idx = buf.find(b"\n")
        if idx == -1:
            break
        raw_line = bytes(buf[:idx])
        del buf[:idx + 1]
        teks = raw_line.decode("utf-8", errors="replace").rstrip("\r")
        hasil.append(teks)
    return hasil


# ==============================================================================
# Kelas ChatServer (Transport Server Multi-Client)
# ==============================================================================

class ChatServer:
    """
    Server Chat TCP multi-client berbasis threading yang berkomunikasi
    dengan lapisan GUI melalui antrean event (queue.Queue).
    """

    def __init__(self, host: str = "0.0.0.0", port: int = 5050, log_path: Path | str | None = None):
        self.host = host
        self.port = port
        self.log_path = Path(log_path) if log_path else Path(__file__).resolve().parent / "log_chat.txt"

        # Registry client aktif: {socket_conn: {"addr": (ip, port), "nick": str}}
        self.clients: dict[socket.socket, dict] = {}
        # Registry pesan terstruktur untuk validasi edit/hapus: {msg_id: dict}
        self.messages: dict[str, dict] = {}
        self.lock = threading.RLock()
        self.log_lock = threading.Lock()

        self.stop_event = threading.Event()
        self.events: queue.Queue = queue.Queue()

        self._server_sock: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._running = False

    @property
    def is_running(self) -> bool:
        """Mengembalikan True jika server sedang aktif mendengarkan koneksi."""
        with self.lock:
            return self._running

    def _catat_log(self, sumber: str, pesan: str) -> None:
        """
        Mencatat aktivitas server dan pesan ke file log_chat.txt secara thread-safe
        dengan format: [YYYY-MM-DD HH:MM:SS] sumber | pesan
        dan meneruskan salinan baris log ke antrean GUI.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        baris = f"[{timestamp}] {sumber} | {pesan}"

        with self.log_lock:
            try:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(baris + "\n")
            except OSError as e:
                self.events.put(("error", f"Gagal menulis log ke {self.log_path}: {e}"))

        self.events.put(("log", baris))

    def _emit_clients(self) -> None:
        """
        Mengirim snapshot daftar client terhubung ke GUI dan menyiarkan
        pembaruan daftar user online (USERS:...) ke seluruh client aktif.
        """
        with self.lock:
            snapshot = [
                {
                    "nick": info["nick"],
                    "addr": f"{info['addr'][0]}:{info['addr'][1]}",
                }
                for info in self.clients.values()
            ]
            nicks = [info["nick"] for info in self.clients.values()]

        self.events.put(("clients", snapshot))
        self._broadcast_raw(wire("USERS:" + ",".join(nicks)), pengirim=None)

    def _broadcast_raw(self, payload: bytes, pengirim: socket.socket | None = None) -> None:
        """
        Mengirimkan payload bytes ke seluruh client terhubung kecuali pengirim.
        Socket yang gagal kirim dibersihkan secara aman.
        """
        with self.lock:
            daftar = list(self.clients.keys())

        mati: list[socket.socket] = []
        for conn in daftar:
            if conn is pengirim:
                continue
            try:
                conn.sendall(payload)
            except OSError:
                mati.append(conn)

        if mati:
            for conn in mati:
                self._hapus_client(conn, alasan="terputus saat kirim")

    def _hapus_client(self, conn: socket.socket, alasan: str = "keluar") -> None:
        """Menghapus client dari registry, menutup socket, dan memperbarui UI."""
        info = None
        with self.lock:
            if conn in self.clients:
                info = self.clients.pop(conn)

        try:
            conn.close()
        except OSError:
            pass

        if info is not None:
            addr_str = f"{info['addr'][0]}:{info['addr'][1]}"
            nick = info["nick"]
            self._catat_log(addr_str, f"{nick} {alasan}")
            self._emit_clients()

    def start(self) -> None:
        """
        Memulai server TCP: membuat socket, bind, listen, dan menjalankan
        thread penerima koneksi (_accept_loop).
        Melempar OSError jika port sudah digunakan atau alamat tidak valid.
        """
        with self.lock:
            if self._running:
                return

            self.stop_event.clear()
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((self.host, self.port))
                sock.listen()
                sock.settimeout(0.5)
            except OSError:
                sock.close()
                raise

            self._server_sock = sock
            self._running = True

        self.events.put(("status", "ONLINE"))
        self._catat_log(f"{self.host}:{self.port}", f"Server dimulai di port {self.port}")
        self._emit_clients()

        self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._accept_thread.start()

    def _accept_loop(self) -> None:
        """Loop utama untuk menerima koneksi client baru hingga stop_event aktif."""
        while not self.stop_event.is_set():
            sock = self._server_sock
            if sock is None:
                break
            try:
                conn, addr = sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            if self.stop_event.is_set():
                try:
                    conn.close()
                except OSError:
                    pass
                break

            nick_awal = f"User_{addr[1]}"
            with self.lock:
                self.clients[conn] = {"addr": addr, "nick": nick_awal}

            addr_str = f"{addr[0]}:{addr[1]}"
            self._catat_log(addr_str, f"Terhubung sebagai {nick_awal}")
            self._emit_clients()

            t = threading.Thread(target=self._handle, args=(conn, addr), daemon=True)
            t.start()

    def _handle(self, conn: socket.socket, addr: tuple) -> None:
        """
        Thread worker per client. Membaca stream dengan lines_from(),
        memproses perintah (/online, /pm, /keluar) dan menyiarkan pesan publik.
        """
        addr_str = f"{addr[0]}:{addr[1]}"
        buf = bytearray()
        sudah_keluar_rapi = False

        try:
            conn.settimeout(0.5)
            while not self.stop_event.is_set():
                try:
                    chunk = conn.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break

                if not chunk:
                    break

                buf.extend(chunk)
                for baris in lines_from(buf):
                    teks = baris.strip()
                    if not teks:
                        continue

                    # 0. Paket JSON terstruktur: "MSG:{...}" (Reply, Forward, Media, Edit, Hapus)
                    if teks.startswith("MSG:"):
                        self._handle_packet(conn, addr_str, teks[4:])
                        continue

                    # 1. Handshake bergabung: "*** {nick} bergabung ***"
                    if teks.startswith("***") and "bergabung ***" in teks:
                        parts = teks.split()
                        if len(parts) >= 3:
                            nick_baru = parts[1]
                            with self.lock:
                                if conn in self.clients:
                                    self.clients[conn]["nick"] = nick_baru
                            self._catat_log(addr_str, f"Identitas client: {nick_baru}")
                            self._emit_clients()
                        self._broadcast_raw(wire(teks), pengirim=conn)
                        continue

                    # 2. Notifikasi keluar: "*** {nick} keluar ***"
                    if teks.startswith("***") and "keluar ***" in teks:
                        sudah_keluar_rapi = True
                        self._broadcast_raw(wire(teks), pengirim=conn)
                        return

                    # 3. Ekstrak perintah diawali '/'
                    cmd = None
                    if teks.startswith("/"):
                        cmd = teks
                    elif teks.startswith("[") and "] /" in teks:
                        idx = teks.find("] /")
                        cmd = teks[idx + 2:].strip()

                    if cmd:
                        if cmd.lower() == "/keluar":
                            with self.lock:
                                nick_out = self.clients.get(conn, {}).get("nick", "anonim")
                            sudah_keluar_rapi = True
                            self._broadcast_raw(wire(f"*** {nick_out} keluar ***"), pengirim=conn)
                            return

                        if cmd.lower() in ("/online", "/users", "/siapa"):
                            with self.lock:
                                nicks = [info["nick"] for info in self.clients.values()]
                            balasan = f"[SERVER] Pengguna online ({len(nicks)}): {', '.join(nicks)}"
                            try:
                                conn.sendall(wire(balasan))
                                conn.sendall(wire("USERS:" + ",".join(nicks)))
                            except OSError:
                                pass
                            self._catat_log(addr_str, "Meminta daftar /online")
                            continue

                        if cmd.lower().startswith("/pm ") or cmd.lower().startswith("/w "):
                            self._proses_pm(conn, addr_str, cmd)
                            continue

                    # 4. Pesan chat publik
                    with self.lock:
                        nick_pengirim = self.clients.get(conn, {}).get("nick", "anonim")

                    if not teks.startswith("["):
                        pesan_publik = f"[{nick_pengirim}] {teks}"
                    else:
                        pesan_publik = teks

                    self._catat_log(addr_str, pesan_publik)
                    self._broadcast_raw(wire(pesan_publik), pengirim=conn)

        finally:
            alasan = "keluar" if sudah_keluar_rapi else "terputus"
            self._hapus_client(conn, alasan=alasan)

    def _handle_packet(self, conn: socket.socket, addr_str: str, raw_json: str) -> None:
        """
        Memproses paket JSON terstruktur (MSG:{...}) dari client:
        - chat / pm (mendukung reply_to dan forwarded)
        - media (gambar, video, suara/audio)
        - edit (edit pesan milik sendiri)
        - delete (hapus pesan milik sendiri untuk semua)
        """
        try:
            pkt = json.loads(raw_json)
        except json.JSONDecodeError:
            return

        if not isinstance(pkt, dict):
            return

        with self.lock:
            pengirim = self.clients.get(conn, {}).get("nick", "anonim")

        pkt["sender"] = pengirim
        jenis = pkt.get("type", "chat")

        if jenis in ("chat", "pm", "media"):
            msg_id = str(pkt.get("id") or uuid.uuid4().hex[:10])
            pkt["id"] = msg_id
            target = pkt.get("target")

            # Simpan metadata untuk validasi edit & hapus nanti
            with self.lock:
                self.messages[msg_id] = {
                    "id": msg_id,
                    "sender": pengirim,
                    "target": target,
                    "type": jenis,
                    "deleted": False,
                }

            payload = wire("MSG:" + json.dumps(pkt, ensure_ascii=False))

            if target:
                # Kirim unicast ke target + pengirim
                target_conn = None
                target_asli = target
                with self.lock:
                    for c, info in self.clients.items():
                        if info["nick"].lower() == str(target).lower():
                            target_conn = c
                            target_asli = info["nick"]
                            break

                if target_conn is None:
                    try:
                        conn.sendall(wire(f"[SERVER] Pengguna '{target}' tidak ditemukan atau sedang offline."))
                    except OSError:
                        pass
                    return

                pkt["target"] = target_asli
                payload = wire("MSG:" + json.dumps(pkt, ensure_ascii=False))
                try:
                    target_conn.sendall(payload)
                    if target_conn is not conn:
                        conn.sendall(payload)
                except OSError:
                    pass
            else:
                # Siarkan ke semua client (termasuk pengirim agar ID pesan sinkron)
                self._broadcast_raw(payload, pengirim=None)

            # Catat log secara ringkas (jangan tulis base64 ke log)
            if jenis == "media":
                mk = pkt.get("media_kind", "file")
                fn = pkt.get("filename", "media")
                sz = format_ukuran(int(pkt.get("size", 0)))
                self._catat_log(addr_str, f"[MEDIA:{mk}] {pengirim}: {fn} ({sz})")
            else:
                prefix_pm = f"[PM->{target}] " if target else ""
                self._catat_log(addr_str, f"{prefix_pm}[{pengirim}] {pkt.get('text', '')}")

        elif jenis == "edit":
            msg_id = str(pkt.get("id", ""))
            new_text = str(pkt.get("text", "")).strip()
            if not msg_id or not new_text:
                return

            with self.lock:
                meta = self.messages.get(msg_id)
                if not meta or meta["sender"] != pengirim or meta["deleted"]:
                    return
                target = meta.get("target")

            out_pkt = {
                "id": msg_id,
                "type": "edit",
                "sender": pengirim,
                "target": target,
                "text": new_text,
            }
            payload = wire("MSG:" + json.dumps(out_pkt, ensure_ascii=False))
            self._kirim_sesuai_target(conn, target, payload)
            self._catat_log(addr_str, f"[EDIT] {pengirim} mengubah pesan {msg_id}")

        elif jenis == "delete":
            msg_id = str(pkt.get("id", ""))
            if not msg_id:
                return

            with self.lock:
                meta = self.messages.get(msg_id)
                if not meta or meta["sender"] != pengirim:
                    return
                meta["deleted"] = True
                target = meta.get("target")

            out_pkt = {
                "id": msg_id,
                "type": "delete",
                "sender": pengirim,
                "target": target,
            }
            payload = wire("MSG:" + json.dumps(out_pkt, ensure_ascii=False))
            self._kirim_sesuai_target(conn, target, payload)
            self._catat_log(addr_str, f"[HAPUS] {pengirim} menghapus pesan {msg_id}")

    def _kirim_sesuai_target(self, pengirim_conn: socket.socket, target: str | None, payload: bytes) -> None:
        """Mengirim payload ke seluruh client jika publik, atau ke pengirim + target jika PM."""
        if target:
            target_conn = None
            with self.lock:
                for c, info in self.clients.items():
                    if info["nick"].lower() == str(target).lower():
                        target_conn = c
                        break
            try:
                pengirim_conn.sendall(payload)
            except OSError:
                pass
            if target_conn is not None and target_conn is not pengirim_conn:
                try:
                    target_conn.sendall(payload)
                except OSError:
                    pass
        else:
            self._broadcast_raw(payload, pengirim=None)

    def _proses_pm(self, conn: socket.socket, addr_str: str, cmd: str) -> None:
        """Menangani perintah pesan pribadi (/pm <target> <pesan>)."""
        parts = cmd.split(maxsplit=2)
        if len(parts) < 3 or not parts[2].strip():
            try:
                conn.sendall(wire("[SERVER] Format salah! Gunakan: /pm <nickname> <pesan>"))
            except OSError:
                pass
            return

        target_nama = parts[1].strip()
        isi_pm = parts[2].strip()

        target_conn: socket.socket | None = None
        target_nama_asli = target_nama
        with self.lock:
            pengirim_nama = self.clients.get(conn, {}).get("nick", "anonim")
            for c, info in self.clients.items():
                if info["nick"].lower() == target_nama.lower():
                    target_conn = c
                    target_nama_asli = info["nick"]
                    break

        if target_conn is None:
            try:
                conn.sendall(wire(f"[SERVER] Pengguna '{target_nama}' tidak ditemukan atau sedang offline."))
            except OSError:
                pass
            return

        if target_conn is conn:
            try:
                conn.sendall(wire("[SERVER] Anda tidak dapat mengirim pesan pribadi ke diri sendiri."))
            except OSError:
                pass
            return

        try:
            target_conn.sendall(wire(f"[Bisikan dari {pengirim_nama}] {isi_pm}"))
            conn.sendall(wire(f"[Bisikan ke {target_nama_asli}] {isi_pm}"))
            self._catat_log(addr_str, f"[PM] {pengirim_nama} -> {target_nama_asli}: {isi_pm}")
        except OSError:
            try:
                conn.sendall(wire(f"[SERVER] Gagal mengirim pesan ke '{target_nama_asli}' (koneksi terputus)."))
            except OSError:
                pass

    def stop(self) -> None:
        """
        Graceful shutdown:
        1. Kirim pesan '[SERVER] Server akan dimatikan' ke semua client.
        2. Tutup seluruh socket client & socket server.
        3. Emit status OFFLINE dan kosongkan daftar client.
        """
        with self.lock:
            if not self._running and self._server_sock is None:
                return
            self.stop_event.set()
            self._running = False
            daftar_client = list(self.clients.keys())
            server_sock = self._server_sock
            self._server_sock = None

        self._catat_log(f"{self.host}:{self.port}", "Server sedang dimatikan (graceful shutdown)...")

        for conn in daftar_client:
            try:
                conn.sendall(wire("[SERVER] Server akan dimatikan"))
            except OSError:
                pass

        with self.lock:
            for conn in daftar_client:
                self.clients.pop(conn, None)
                try:
                    conn.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    conn.close()
                except OSError:
                    pass

        if server_sock is not None:
            try:
                server_sock.close()
            except OSError:
                pass

        if self._accept_thread and self._accept_thread.is_alive():
            self._accept_thread.join(timeout=1.5)

        self.events.put(("clients", []))
        self.events.put(("status", "OFFLINE"))
        self._catat_log(f"{self.host}:{self.port}", "Server berhenti sepenuhnya.")


# ==============================================================================
# Kelas ChatConnection (Transport Client Worker)
# ==============================================================================

class ChatConnection:
    """
    Worker koneksi TCP untuk aplikasi client GUI.
    Menjalankan I/O jaringan di background thread agar GUI selalu responsif.
    """

    def __init__(self):
        self.events: queue.Queue = queue.Queue()
        self.outbox: queue.Queue = queue.Queue()
        self.stop_event = threading.Event()

        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._nick = "anonim"
        self._connected = False
        self._lock = threading.Lock()

    @property
    def is_connected(self) -> bool:
        """Mengembalikan True jika socket client masih terhubung ke server."""
        with self._lock:
            return self._connected

    def connect(self, host: str, port: int, nick: str) -> None:
        """Memulai koneksi TCP ke server di background thread."""
        with self._lock:
            if self._connected:
                return
            self._nick = nick.strip() or "anonim"
            self.stop_event.clear()
            # Kosongkan outbox lama jika ada
            while not self.outbox.empty():
                try:
                    self.outbox.get_nowait()
                except queue.Empty:
                    break

        self._thread = threading.Thread(
            target=self._run,
            args=(host.strip(), port, self._nick),
            daemon=True,
        )
        self._thread.start()

    def _run(self, host: str, port: int, nick: str) -> None:
        """Loop utama koneksi: connect -> reader/writer -> cleanup."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5.0)
        try:
            sock.connect((host, port))
        except ConnectionRefusedError:
            sock.close()
            self.events.put(("error", f"Server di {host}:{port} belum aktif atau menolak koneksi."))
            self.events.put(("disconnected", "Gagal terhubung"))
            return
        except OSError as e:
            sock.close()
            self.events.put(("error", f"Gagal terhubung ke {host}:{port}: {e}"))
            self.events.put(("disconnected", "Gagal terhubung"))
            return

        with self._lock:
            self._sock = sock
            self._connected = True

        # Kirim notifikasi bergabung pertama kali
        try:
            sock.sendall(wire(f"*** {nick} bergabung ***"))
        except OSError as e:
            self._cleanup("Koneksi gagal saat handshake")
            self.events.put(("error", f"Gagal mengirim identitas ke server: {e}"))
            return

        self.events.put(("connected", f"{host}:{port}"))

        # Jalankan thread khusus pengirim outbox agar send dan recv tidak saling menunggu
        writer = threading.Thread(target=self._writer_loop, args=(sock,), daemon=True)
        writer.start()

        # Reader loop di thread ini
        buf = bytearray()
        alasan_putus = "Koneksi ke server terputus"
        sock.settimeout(0.2)
        try:
            while not self.stop_event.is_set():
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break

                if not chunk:
                    break

                buf.extend(chunk)
                for line in lines_from(buf):
                    if line.startswith("USERS:"):
                        raw_users = line[6:]
                        daftar = [u for u in raw_users.split(",") if u]
                        self.events.put(("users", daftar))
                    elif line.startswith("MSG:"):
                        try:
                            pkt = json.loads(line[4:])
                            if isinstance(pkt, dict):
                                self.events.put(("packet", pkt))
                        except json.JSONDecodeError:
                            pass
                    else:
                        self.events.put(("received", line))
        finally:
            if self.stop_event.is_set():
                alasan_putus = "Diputus oleh pengguna"
            self._cleanup(alasan_putus)

    def _writer_loop(self, sock: socket.socket) -> None:
        """Mengambil pesan dari outbox dan mengirimkannya ke socket."""
        while not self.stop_event.is_set():
            try:
                text = self.outbox.get(timeout=0.1)
            except queue.Empty:
                continue

            if text is None:
                break

            try:
                sock.sendall(wire(text))
                # Jangan tampilkan ulang pesan kontrol internal atau paket MSG: (karena server memantulkan ke pengirim)
                if (
                    not text.startswith("*** ")
                    and not text.startswith("MSG:")
                    and text.strip() != "/keluar"
                ):
                    self.events.put(("sent", text))
            except OSError:
                self.stop_event.set()
                break

    def send(self, text: str) -> None:
        """Menjadwalkan pengiriman teks pesan atau perintah ke server."""
        if not self.is_connected:
            return
        self.outbox.put(text)

    def send_packet(self, packet: dict) -> str:
        """Mengirimkan paket JSON terstruktur (MSG:{...}) melalui outbox."""
        msg_id = str(packet.get("id") or uuid.uuid4().hex[:10])
        packet["id"] = msg_id
        if self.is_connected:
            self.outbox.put("MSG:" + json.dumps(packet, ensure_ascii=False))
        return msg_id

    def send_chat(
        self,
        text: str,
        target: str | None = None,
        reply_to: dict | None = None,
        forwarded: bool = False,
    ) -> str:
        """Mengirim pesan teks terstruktur (mendukung reply, forward, dan PM)."""
        pkt = {
            "type": "pm" if target else "chat",
            "target": target,
            "text": text,
            "reply_to": reply_to,
            "forwarded": forwarded,
        }
        return self.send_packet(pkt)

    def send_media(
        self,
        file_path: Path | str,
        caption: str = "",
        target: str | None = None,
        reply_to: dict | None = None,
        forwarded: bool = False,
    ) -> str:
        """Membaca berkas gambar/video/suara, mengemas ke base64, dan mengirimnya."""
        path = Path(file_path)
        raw_bytes = path.read_bytes()
        if len(raw_bytes) > MAX_MEDIA_BYTES:
            raise ValueError(
                f"Ukuran berkas {format_ukuran(len(raw_bytes))} melebihi batas maksimal 25 MB."
            )

        pkt = {
            "type": "media",
            "target": target,
            "media_kind": deteksi_jenis_media(path.name),
            "filename": path.name,
            "size": len(raw_bytes),
            "data_b64": base64.b64encode(raw_bytes).decode("ascii"),
            "text": caption,
            "reply_to": reply_to,
            "forwarded": forwarded,
        }
        return self.send_packet(pkt)

    def edit_message(self, msg_id: str, new_text: str) -> None:
        """Mengirim permintaan edit pesan milik sendiri ke server."""
        if not self.is_connected:
            return
        self.outbox.put("MSG:" + json.dumps({
            "type": "edit",
            "id": msg_id,
            "text": new_text,
        }, ensure_ascii=False))

    def delete_message(self, msg_id: str) -> None:
        """Mengirim permintaan hapus pesan milik sendiri untuk semua client."""
        if not self.is_connected:
            return
        self.outbox.put("MSG:" + json.dumps({
            "type": "delete",
            "id": msg_id,
        }, ensure_ascii=False))

    def disconnect(self) -> None:
        """Memutus koneksi client secara rapi dari GUI."""
        with self._lock:
            sock = self._sock
            was_connected = self._connected

        if was_connected and sock is not None:
            try:
                sock.sendall(wire(f"*** {self._nick} keluar ***"))
            except OSError:
                pass

        self.stop_event.set()
        self.outbox.put(None)

        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    def _cleanup(self, alasan: str) -> None:
        """Membersihkan socket dan memberi tahu GUI bahwa koneksi telah terputus."""
        self.stop_event.set()
        self.outbox.put(None)

        with self._lock:
            sock = self._sock
            self._sock = None
            was_connected = self._connected
            self._connected = False

        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

        if was_connected:
            self.events.put(("users", []))
            self.events.put(("disconnected", alasan))
