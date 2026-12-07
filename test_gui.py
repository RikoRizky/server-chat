"""
test_gui.py
Uji integrasi ringan untuk ui_common.py, ServerApp, dan ClientApp.
Aman dilewati (skip) secara otomatis apabila berjalan di lingkungan headless tanpa display.
"""

import tkinter as tk
import unittest
from unittest.mock import patch

from chat_client_desktop import ClientApp
from chat_server_desktop import ServerApp
import ui_common


class TestUiCommon(unittest.TestCase):
    """Pengujian helper non-display di ui_common.py."""

    def test_port_number_valid_dan_invalid(self):
        self.assertEqual(ui_common.port_number("5050"), 5050)
        with self.assertRaises(ValueError):
            ui_common.port_number("bukan_angka")
        with self.assertRaises(ValueError):
            ui_common.port_number("99999")

    def test_data_dir_exists(self):
        d = ui_common.data_dir()
        self.assertTrue(d.exists())
        self.assertTrue(d.is_dir())


class TestDesktopGuiApps(unittest.TestCase):
    """Pengujian instansiasi dan polling event pada ServerApp dan ClientApp."""

    def setUp(self):
        try:
            self.root = tk.Tk()
            self.root.withdraw()
        except tk.TclError as e:
            raise unittest.SkipTest(f"Lingkungan headless tanpa display Tkinter: {e}")

    def tearDown(self):
        if hasattr(self, "root"):
            try:
                self.root.destroy()
            except tk.TclError:
                pass

    def test_server_app_dan_validasi_port(self):
        app = ServerApp(self.root)
        self.assertEqual(app.lbl_status.cget("text"), "OFFLINE")

        # Uji validasi port salah di UI
        app.var_port.set("abc")
        with patch("chat_server_desktop.messagebox.showerror") as mock_err:
            app.start_server()
            mock_err.assert_called_once()
        self.assertEqual(app.lbl_status.cget("text"), "OFFLINE")
        app.on_close()

    def test_client_app_dan_polling_event(self):
        app = ClientApp(self.root)
        self.assertEqual(app.lbl_status.cget("text"), "• Offline")

        # Simulasi event masuk ke antrean ChatConnection
        app.conn.events.put(("users", ["Budi", "Ani"]))
        app.conn.events.put(("received", "[Ani] Halo dari test"))
        app.drain_events()

        self.assertEqual(app.list_users.size(), 2)
        self.assertEqual(app.list_users.get(0), "Budi")
        isi_chat = app.text_chat.get("1.0", tk.END)
        self.assertIn("[Ani] Halo dari test", isi_chat)
        app.on_close()


if __name__ == "__main__":
    unittest.main()
