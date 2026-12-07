"""
chat_client_desktop.py
Aplikasi Desktop GUI Ruang Percakapan Client Chat TCP (Tkinter).
Sesuai acuan Slide 7 & fitur pengembangan Slide 8 Praktikum Network Programming.
"""

from datetime import datetime
import queue
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from chat_core import ChatConnection
import ui_common


class ClientApp:
    """Antarmuka GUI Ruang Percakapan untuk client Chat TCP."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.style = ui_common.setup(root, "Client Chat TCP — Ruang Percakapan")
        self.root.geometry("940x640")
        self.root.minsize(780, 520)

        self.conn = ChatConnection()
        self._after_id: str | None = None
        self._riwayat_baris: list[tuple[str, str | None]] = []

        self._bangun_ui()
        self._set_connected_ui(False)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.poll()

    def _bangun_ui(self) -> None:
        """Membangun seluruh komponen GUI Ruang Percakapan Client."""
        # 1. Header Banner
        header = tk.Frame(self.root, bg=ui_common.PALET["header_bg"], padx=20, pady=14)
        header.pack(fill="x")

        tk.Label(
            header,
            text="NETWORK PROGRAMMING / CLIENT — Ruang percakapan",
            bg=ui_common.PALET["header_bg"],
            fg=ui_common.PALET["header_fg"],
            font=("Helvetica Neue", 15, "bold"),
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            header,
            text="TCP Socket • Multi-client • Pesan real-time",
            bg=ui_common.PALET["header_bg"],
            fg=ui_common.PALET["header_sub"],
            font=("Helvetica Neue", 10),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        container = ttk.Frame(self.root, padding=16)
        container.pack(fill="both", expand=True)

        # 2. Baris Koneksi
        koneksi_bar = tk.Frame(
            container,
            bg=ui_common.PALET["card_bg"],
            highlightbackground=ui_common.PALET["border"],
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        koneksi_bar.pack(fill="x", pady=(0, 10))

        tk.Label(
            koneksi_bar,
            text="Alamat server:",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["text"],
            font=("Helvetica Neue", 11, "bold"),
        ).pack(side="left")

        self.var_host = tk.StringVar(value="127.0.0.1")
        self.entry_host = ttk.Entry(koneksi_bar, textvariable=self.var_host, width=16)
        self.entry_host.pack(side="left", padx=(6, 12))

        tk.Label(
            koneksi_bar,
            text="Port:",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["text"],
            font=("Helvetica Neue", 11, "bold"),
        ).pack(side="left")

        self.var_port = tk.StringVar(value="5050")
        self.entry_port = ttk.Entry(koneksi_bar, textvariable=self.var_port, width=7)
        self.entry_port.pack(side="left", padx=(6, 12))

        tk.Label(
            koneksi_bar,
            text="Nickname:",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["text"],
            font=("Helvetica Neue", 11, "bold"),
        ).pack(side="left")

        self.var_nick = tk.StringVar(value="Budi")
        self.entry_nick = ttk.Entry(koneksi_bar, textvariable=self.var_nick, width=14)
        self.entry_nick.pack(side="left", padx=(6, 12))

        self.btn_connect = ttk.Button(
            koneksi_bar,
            text="Hubungkan",
            style="Accent.TButton",
            command=self.connect_server,
        )
        self.btn_connect.pack(side="left", padx=(0, 6))

        self.btn_disconnect = ttk.Button(
            koneksi_bar,
            text="Putus koneksi",
            style="Danger.TButton",
            command=self.disconnect_server,
            state="disabled",
        )
        self.btn_disconnect.pack(side="left")

        # 3. Baris Status & Utilitas (Termasuk Pencarian Riwayat - Fitur Tambahan 1)
        util_bar = ttk.Frame(container)
        util_bar.pack(fill="x", pady=(0, 10))

        self.lbl_status = tk.Label(
            util_bar,
            text="• Offline",
            bg=ui_common.PALET["bg"],
            fg=ui_common.PALET["offline"],
            font=("Helvetica Neue", 11, "bold"),
            anchor="w",
        )
        self.lbl_status.pack(side="left")

        ttk.Button(
            util_bar,
            text="Simpan riwayat",
            style="Secondary.TButton",
            command=self.save_history,
        ).pack(side="right", padx=(6, 0))

        ttk.Button(
            util_bar,
            text="Bersihkan",
            style="Secondary.TButton",
            command=self.clear_chat,
        ).pack(side="right", padx=(6, 0))

        # Pencarian Riwayat Chat
        self.var_search = tk.StringVar()
        self.var_search.trace_add("write", lambda *_: self.filter_or_highlight_history())

        self.entry_search = ttk.Entry(util_bar, textvariable=self.var_search, width=20)
        self.entry_search.pack(side="right", padx=(4, 6))

        tk.Label(
            util_bar,
            text="Cari riwayat:",
            bg=ui_common.PALET["bg"],
            fg=ui_common.PALET["muted"],
            font=("Helvetica Neue", 10),
        ).pack(side="right")

        # 4. Panel Utama (2 Kolom: Kiri Area Percakapan, Kanan Sidebar Pengguna Online)
        utama = ttk.Frame(container)
        utama.pack(fill="both", expand=True)
        utama.columnconfigure(0, weight=4)
        utama.columnconfigure(1, weight=1)
        utama.rowconfigure(0, weight=1)

        # Panel Kiri: Area Percakapan
        chat_card = tk.Frame(
            utama,
            bg=ui_common.PALET["card_bg"],
            highlightbackground=ui_common.PALET["border"],
            highlightthickness=1,
            padx=10,
            pady=10,
        )
        chat_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        self.text_chat = tk.Text(
            chat_card,
            state="disabled",
            wrap="word",
            bg="#FFFFFF",
            fg=ui_common.PALET["text"],
            font=("Helvetica Neue", 11),
            relief="flat",
            padx=6,
            pady=6,
        )
        ui_common.configure_text_tags(self.text_chat)

        chat_scroll = ttk.Scrollbar(chat_card, orient="vertical", command=self.text_chat.yview)
        self.text_chat.configure(yscrollcommand=chat_scroll.set)
        self.text_chat.pack(side="left", fill="both", expand=True)
        chat_scroll.pack(side="right", fill="y")

        # Panel Kanan (Sidebar): Pengguna Online (Fitur Tambahan 2)
        sidebar = tk.Frame(
            utama,
            bg=ui_common.PALET["card_bg"],
            highlightbackground=ui_common.PALET["border"],
            highlightthickness=1,
            padx=10,
            pady=10,
        )
        sidebar.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        tk.Label(
            sidebar,
            text="Pengguna online",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["header_bg"],
            font=("Helvetica Neue", 11, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        self.list_users = tk.Listbox(
            sidebar,
            bg="#F8FAFC",
            fg=ui_common.PALET["text"],
            font=("Helvetica Neue", 11),
            relief="flat",
            highlightthickness=1,
            highlightbackground=ui_common.PALET["border"],
            selectbackground=ui_common.PALET["accent"],
            selectforeground="#FFFFFF",
        )
        self.list_users.pack(fill="both", expand=True)
        self.list_users.bind("<Double-Button-1>", self._isi_pm_dari_daftar)

        ttk.Button(
            sidebar,
            text="Kirim PM (/pm)",
            style="Secondary.TButton",
            command=self._isi_pm_dari_daftar,
        ).pack(fill="x", pady=(8, 0))

        # 5. Baris Kirim Pesan
        kirim_bar = ttk.Frame(container)
        kirim_bar.pack(fill="x", pady=(10, 0))

        self.var_msg = tk.StringVar()
        self.entry_msg = ttk.Entry(kirim_bar, textvariable=self.var_msg)
        self.entry_msg.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.entry_msg.bind("<Return>", lambda _e: self.send_message())

        self.btn_send = ttk.Button(
            kirim_bar,
            text="Kirim pesan",
            style="Accent.TButton",
            command=self.send_message,
            state="disabled",
        )
        self.btn_send.pack(side="right")

    def _set_connected_ui(self, connected: bool, info: str = "") -> None:
        """Mengatur state widget saat terhubung maupun offline."""
        if connected:
            self.lbl_status.configure(text=f"• Terhubung ke {info}", fg=ui_common.PALET["online"])
            self.btn_connect.configure(state="disabled")
            self.btn_disconnect.configure(state="normal")
            self.entry_host.configure(state="disabled")
            self.entry_port.configure(state="disabled")
            self.entry_nick.configure(state="disabled")
            self.entry_msg.configure(state="normal")
            self.btn_send.configure(state="normal")
            self.entry_msg.focus_set()
        else:
            self.lbl_status.configure(text="• Offline", fg=ui_common.PALET["offline"])
            self.btn_connect.configure(state="normal")
            self.btn_disconnect.configure(state="disabled")
            self.entry_host.configure(state="normal")
            self.entry_port.configure(state="normal")
            self.entry_nick.configure(state="normal")
            self.entry_msg.configure(state="disabled")
            self.btn_send.configure(state="disabled")

    def _tambah_chat(self, teks: str, tag: str | None = None) -> None:
        """Menambahkan pesan dengan timestamp [HH:MM:SS] ke riwayat & widget chat."""
        ts = datetime.now().strftime("%H:%M:%S")
        baris = f"[{ts}] {teks}"
        self._riwayat_baris.append((baris, tag))

        kata = self.var_search.get().strip().lower()
        if not kata or kata in baris.lower():
            ui_common.append(self.text_chat, baris, tag=tag)
            if kata:
                self._highlight_kata(kata)

    def _highlight_kata(self, kata: str) -> None:
        """Menyorot kemunculan kata kunci pencarian pada widget tk.Text."""
        self.text_chat.tag_remove("search_hit", "1.0", tk.END)
        if not kata:
            return
        pos = "1.0"
        while True:
            idx = self.text_chat.search(kata, pos, stopindex=tk.END, nocase=True)
            if not idx:
                break
            akhir = f"{idx}+{len(kata)}c"
            self.text_chat.tag_add("search_hit", idx, akhir)
            pos = akhir

    def filter_or_highlight_history(self) -> None:
        """Memfilter baris percakapan dan menyorot kata kunci pencarian secara real-time."""
        kata = self.var_search.get().strip().lower()
        self.text_chat.configure(state="normal")
        self.text_chat.delete("1.0", tk.END)
        for baris, tag in self._riwayat_baris:
            if not kata or kata in baris.lower():
                teks = baris if baris.endswith("\n") else baris + "\n"
                if tag:
                    self.text_chat.insert(tk.END, teks, tag)
                else:
                    self.text_chat.insert(tk.END, teks)
        self.text_chat.configure(state="disabled")
        if kata:
            self._highlight_kata(kata)
        self.text_chat.see(tk.END)

    def _isi_pm_dari_daftar(self, _event=None) -> None:
        """Mengisi kotak input pesan dengan '/pm <nama> ' saat user diklik di sidebar."""
        pilihan = self.list_users.curselection()
        if not pilihan:
            return
        nama = self.list_users.get(pilihan[0])
        self.var_msg.set(f"/pm {nama} ")
        self.entry_msg.focus_set()
        self.entry_msg.icursor(tk.END)

    def connect_server(self) -> None:
        """Memvalidasi input koneksi dan menghubungkan ChatConnection ke server."""
        host = self.var_host.get().strip() or "127.0.0.1"
        nick = self.var_nick.get().strip() or "anonim"
        self.var_nick.set(nick)

        try:
            port = ui_common.port_number(self.var_port.get())
        except ValueError as e:
            messagebox.showerror("Port Tidak Valid", str(e), parent=self.root)
            return

        self.btn_connect.configure(state="disabled")
        self.lbl_status.configure(text=f"• Menghubungkan ke {host}:{port}...", fg=ui_common.PALET["accent"])
        self.conn.connect(host, port, nick)

    def disconnect_server(self) -> None:
        """Memutus koneksi dari server."""
        self.conn.disconnect()
        self._set_connected_ui(False)
        self._update_users_list([])

    def send_message(self) -> None:
        """Mengirim pesan atau perintah (/online, /pm, /keluar) ke server."""
        if not self.conn.is_connected:
            return

        teks = self.var_msg.get().strip()
        if not teks:
            return

        self.var_msg.set("")
        if teks.lower() == "/keluar":
            self.disconnect_server()
            return

        self.conn.send(teks)

    def clear_chat(self) -> None:
        """Membersihkan tampilan area percakapan dan riwayat lokal."""
        self._riwayat_baris.clear()
        self.text_chat.configure(state="normal")
        self.text_chat.delete("1.0", tk.END)
        self.text_chat.configure(state="disabled")

    def save_history(self) -> None:
        """Menyimpan riwayat percakapan saat ini ke berkas .txt."""
        if not self._riwayat_baris:
            messagebox.showinfo("Info", "Belum ada riwayat percakapan untuk disimpan.", parent=self.root)
            return

        default_name = f"riwayat_chat_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Simpan Riwayat Percakapan",
            initialdir=str(ui_common.data_dir()),
            initialfile=default_name,
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not path:
            return

        try:
            with open(path, "w", encoding="utf-8") as f:
                for baris, _ in self._riwayat_baris:
                    f.write(baris + "\n")
            messagebox.showinfo("Berhasil", f"Riwayat berhasil disimpan ke:\n{path}", parent=self.root)
        except OSError as e:
            messagebox.showerror("Gagal Menyimpan", f"Tidak dapat menyimpan berkas:\n{e}", parent=self.root)

    def _update_users_list(self, daftar: list[str]) -> None:
        """Memperbarui Listbox pengguna online pada sidebar kanan."""
        self.list_users.delete(0, tk.END)
        for u in daftar:
            self.list_users.insert(tk.END, u)

    def drain_events(self) -> None:
        """Menguras antrean event dari ChatConnection tanpa memblokir GUI."""
        while True:
            try:
                kind, payload = self.conn.events.get_nowait()
            except queue.Empty:
                break

            if kind == "connected":
                self._set_connected_ui(True, payload)
                self._tambah_chat(f"Terhubung ke server {payload}", tag="system")
            elif kind == "sent":
                # Jangan tampilkan perintah /online atau /pm mentah; /pm dibalas server sebagai [Bisikan ke ...]
                if not payload.startswith("/"):
                    self._tambah_chat(f"[Saya] {payload}", tag="self")
            elif kind == "received":
                if payload.startswith("[Bisikan "):
                    self._tambah_chat(payload, tag="pm")
                elif payload.startswith("*** ") or payload.startswith("[SERVER]"):
                    self._tambah_chat(payload, tag="system")
                else:
                    self._tambah_chat(payload, tag=None)
            elif kind == "users":
                self._update_users_list(payload)
            elif kind == "disconnected":
                self._set_connected_ui(False)
                self._update_users_list([])
                self._tambah_chat(f"Terputus: {payload}", tag="system")
            elif kind == "error":
                self._tambah_chat(f"[ERROR] {payload}", tag="error")
                messagebox.showerror("Kesalahan Koneksi", payload, parent=self.root)

    def poll(self) -> None:
        """Loop polling event-driven setiap 60 ms."""
        self.drain_events()
        self._after_id = self.root.after(60, self.poll)

    def on_close(self) -> None:
        """Menutup koneksi secara rapi saat jendela aplikasi ditutup."""
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
        self.conn.disconnect()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    ClientApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
