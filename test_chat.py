"""
test_chat.py
Unit & Integration Test (unittest) untuk memverifikasi 4 kriteria keberhasilan Slide 8
pada modul inti transport TCP (chat_core.py) dan validasi port (ui_common.py).
"""

from pathlib import Path
import queue
import socket
import tempfile
import time
import unittest

from chat_core import ChatConnection, ChatServer, lines_from, wire
import ui_common


def cari_port_bebas() -> int:
    """Mencari nomor port TCP lokal yang sedang tidak digunakan."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def kumpulkan_event(conn: ChatConnection, timeout: float = 2.0) -> list[tuple]:
    """Mengumpulkan event yang masuk ke antrean ChatConnection sampai jeda singkat."""
    hasil = []
    batas = time.monotonic() + timeout
    while time.monotonic() < batas:
        try:
            ev = conn.events.get(timeout=0.05)
            hasil.append(ev)
        except queue.Empty:
            if hasil:
                break
    return hasil


def tunggu_kondisi(predikat, timeout: float = 3.0) -> bool:
    """Menunggu hingga predikat mengembalikan True atau timeout habis."""
    batas = time.monotonic() + timeout
    while time.monotonic() < batas:
        if predikat():
            return True
        time.sleep(0.03)
    return False


class TestFramingDanValidasi(unittest.TestCase):
    """Pengujian utilitas framing TCP dan validasi nomor port."""

    def test_wire_dan_lines_from(self):
        self.assertEqual(wire("Halo dunia"), b"Halo dunia\n")
        self.assertEqual(wire("Halo\r\n"), b"Halo\n")

        # Simulasi stream: 1 pesan terpecah + 2 pesan menempel + 1 sisa belum lengkap
        buf = bytearray()
        buf.extend(b"Baris ")
        self.assertEqual(lines_from(buf), [])

        buf.extend(b"satu\nBaris dua\r\nBaris ")
        self.assertEqual(lines_from(buf), ["Baris satu", "Baris dua"])
        self.assertEqual(bytes(buf), b"Baris ")

        buf.extend(b"tiga\n")
        self.assertEqual(lines_from(buf), ["Baris tiga"])
        self.assertEqual(len(buf), 0)

    def test_validasi_port_salah(self):
        # Kriteria 4: Validasi port salah menghasilkan pesan bahasa Indonesia yang jelas
        for raw in ["", "   ", "abc", "0", "-5", "65536", "70000"]:
            with self.assertRaises(ValueError) as ctx:
                ui_common.port_number(raw)
            self.assertTrue(len(str(ctx.exception)) > 5)

        self.assertEqual(ui_common.port_number("5050"), 5050)
        self.assertEqual(ui_common.port_number(" 8080 "), 8080)


class TestIntegrasiChatServer(unittest.TestCase):
    """Pengujian integrasi sesuai 4 kriteria keberhasilan Slide 8."""

    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.log_path = Path(self.tmp_dir.name) / "log_chat_test.txt"
        self.port = cari_port_bebas()
        self.server = ChatServer(host="127.0.0.1", port=self.port, log_path=self.log_path)
        self.server.start()
        self.clients: list[ChatConnection] = []

    def tearDown(self):
        for c in self.clients:
            c.disconnect()
        self.server.stop()
        self.tmp_dir.cleanup()

    def _buat_dan_hubungkan(self, nick: str) -> ChatConnection:
        c = ChatConnection()
        self.clients.append(c)
        c.connect("127.0.0.1", self.port, nick)
        ok = tunggu_kondisi(lambda: c.is_connected, timeout=3.0)
        self.assertTrue(ok, f"Client {nick} gagal terhubung ke server.")
        return c

    def _kuras_received(self, c: ChatConnection) -> list[str]:
        pesan = []
        while True:
            try:
                kind, payload = c.events.get_nowait()
                if kind == "received":
                    pesan.append(payload)
            except queue.Empty:
                break
        return pesan

    def test_1_tiga_client_bertukar_pesan_online_dan_pm(self):
        """Kriteria 1: 3 client terhubung bersamaan, bertukar pesan, /online, dan /pm privat."""
        c1 = self._buat_dan_hubungkan("Budi")
        c2 = self._buat_dan_hubungkan("Ani")
        c3 = self._buat_dan_hubungkan("Caca")

        # Tunggu registry server mencatat 3 client
        self.assertTrue(tunggu_kondisi(lambda: len(self.server.clients) == 3))
        time.sleep(0.15)
        self._kuras_received(c1)
        self._kuras_received(c2)
        self._kuras_received(c3)

        # Broadcast pesan publik dari Budi
        c1.send("Halo semuanya!")
        self.assertTrue(tunggu_kondisi(
            lambda: any("Halo semuanya!" in m for m in self._kuras_received(c2))
        ))

        # Uji /online oleh Budi
        c1.send("/online")
        self.assertTrue(tunggu_kondisi(
            lambda: any("Pengguna online (3)" in m for m in self._kuras_received(c1))
        ))

        # Uji /pm dari Budi ke Ani -> Caca TIDAK boleh menerima
        c1.send("/pm Ani Rahasia kita berdua")
        ani_dapat = tunggu_kondisi(
            lambda: any("[Bisikan dari Budi] Rahasia kita berdua" in m for m in self._kuras_received(c2))
        )
        self.assertTrue(ani_dapat, "Ani seharusnya menerima pesan PM dari Budi.")
        time.sleep(0.15)
        caca_msgs = self._kuras_received(c3)
        self.assertFalse(
            any("Rahasia kita berdua" in m for m in caca_msgs),
            "Client ke-3 (Caca) tidak boleh menerima pesan PM Budi -> Ani!",
        )

    def test_2_satu_client_keluar_dua_lainnya_tetap_aktif(self):
        """Kriteria 2: 1 client keluar, 2 client lainnya tetap aktif dan bertukar pesan."""
        c1 = self._buat_dan_hubungkan("Budi")
        c2 = self._buat_dan_hubungkan("Ani")
        c3 = self._buat_dan_hubungkan("Caca")

        self.assertTrue(tunggu_kondisi(lambda: len(self.server.clients) == 3))

        # Caca keluar
        c3.disconnect()
        self.assertTrue(tunggu_kondisi(lambda: len(self.server.clients) == 2))
        time.sleep(0.1)
        self._kuras_received(c1)
        self._kuras_received(c2)

        # Budi dan Ani masih bisa bertukar pesan
        c1.send("Masih aktif nih")
        self.assertTrue(tunggu_kondisi(
            lambda: any("Masih aktif nih" in m for m in self._kuras_received(c2))
        ))

    def test_3_server_stop_client_kembali_offline(self):
        """Kriteria 3: Server di-stop, semua client menerima notifikasi dan kembali offline."""
        c1 = self._buat_dan_hubungkan("Budi")
        c2 = self._buat_dan_hubungkan("Ani")
        self.assertTrue(tunggu_kondisi(lambda: len(self.server.clients) == 2))

        self.server.stop()

        self.assertTrue(tunggu_kondisi(lambda: not c1.is_connected and not c2.is_connected))
        self.assertFalse(self.server.is_running)

        ev1 = kumpulkan_event(c1, timeout=0.5)
        self.assertTrue(any(k == "disconnected" for k, _ in ev1))

    def test_4_koneksi_ke_port_tanpa_server_memicu_error(self):
        """Kriteria 4: Koneksi ke port yang tidak memiliki server memicu event 'error'."""
        port_kosong = cari_port_bebas()
        c = ChatConnection()
        c.connect("127.0.0.1", port_kosong, "Tester")

        evs = kumpulkan_event(c, timeout=2.0)
        self.assertTrue(any(k == "error" for k, _ in evs))
        self.assertFalse(c.is_connected)


if __name__ == "__main__":
    unittest.main()
