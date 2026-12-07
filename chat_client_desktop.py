"""
chat_client_desktop.py
Aplikasi Desktop GUI Ruang Percakapan Client Chat TCP (Tkinter).
Dilengkapi fitur ala WhatsApp:
- Reply (Balas pesan)
- Forward (Teruskan pesan ke Publik atau PM)
- Kirim & Terima Gambar, Video, dan Suara/Audio
- Edit Pesan & Hapus Pesan (Hapus untuk semua / Hapus di layar saya)
- Sidebar Pengguna Online real-time & Pencarian Riwayat Chat
"""

import base64
from datetime import datetime
from pathlib import Path
import platform
import queue
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import os

from chat_core import ChatConnection, format_ukuran
import ui_common


class ClientApp:
    """Antarmuka GUI Ruang Percakapan untuk client Chat TCP ala WhatsApp."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.style = ui_common.setup(root, "Client Chat TCP — Ruang Percakapan")
        self.root.geometry("980x680")
        self.root.minsize(820, 560)

        self.conn = ChatConnection()
        self._after_id: str | None = None

        # Penyimpanan pesan terstruktur untuk render ulang (edit, hapus, filter pencarian)
        self._messages: list[dict] = []
        self._msg_by_id: dict[str, dict] = {}
        self._selected_msg_id: str | None = None

        # Mode Reply & Mode Edit
        self._reply_target: dict | None = None
        self._edit_target_id: str | None = None

        # Simpan referensi PhotoImage & widget tombol agar tidak di-garbage-collect
        self._image_refs: list[tk.PhotoImage] = []
        self._online_users: list[str] = []

        # Folder unduhan media
        self._download_dir = ui_common.data_dir() / "downloads_chat"
        self._download_dir.mkdir(parents=True, exist_ok=True)

        self._bangun_ui()
        self._set_connected_ui(False)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.poll()

    def _bangun_ui(self) -> None:
        """Membangun seluruh komponen GUI Ruang Percakapan Client."""
        # 1. Header Banner
        header = tk.Frame(self.root, bg=ui_common.PALET["header_bg"], padx=20, pady=12)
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
            text="TCP Socket • Multi-client • Reply, Forward, Media (Gambar/Video/Suara), Edit & Hapus",
            bg=ui_common.PALET["header_bg"],
            fg=ui_common.PALET["header_sub"],
            font=("Helvetica Neue", 10),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        container = ttk.Frame(self.root, padding=14)
        container.pack(fill="both", expand=True)

        # 2. Baris Koneksi
        koneksi_bar = tk.Frame(
            container,
            bg=ui_common.PALET["card_bg"],
            highlightbackground=ui_common.PALET["border"],
            highlightthickness=1,
            padx=12,
            pady=9,
        )
        koneksi_bar.pack(fill="x", pady=(0, 8))

        tk.Label(
            koneksi_bar,
            text="Alamat server:",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["text"],
            font=("Helvetica Neue", 11, "bold"),
        ).pack(side="left")

        self.var_host = tk.StringVar(value="127.0.0.1")
        self.entry_host = ttk.Entry(koneksi_bar, textvariable=self.var_host, width=15)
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
        self.entry_nick = ttk.Entry(koneksi_bar, textvariable=self.var_nick, width=13)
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

        # 3. Baris Status & Utilitas (Pencarian Riwayat, Bersihkan, Simpan)
        util_bar = ttk.Frame(container)
        util_bar.pack(fill="x", pady=(0, 8))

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

        self.var_search = tk.StringVar()
        self.var_search.trace_add("write", lambda *_: self.render_messages())

        self.entry_search = ttk.Entry(util_bar, textvariable=self.var_search, width=18)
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
            padx=8,
            pady=6,
            cursor="arrow",
        )
        ui_common.configure_text_tags(self.text_chat)

        chat_scroll = ttk.Scrollbar(chat_card, orient="vertical", command=self.text_chat.yview)
        self.text_chat.configure(yscrollcommand=chat_scroll.set)
        self.text_chat.pack(side="left", fill="both", expand=True)
        chat_scroll.pack(side="right", fill="y")

        # Menu Klik Kanan (Context Menu) ala WhatsApp
        self.ctx_menu = tk.Menu(self.root, tearoff=0)
        self.ctx_menu.add_command(label="↩ Balas (Reply)", command=self.start_reply_selected)
        self.ctx_menu.add_command(label="↪ Teruskan (Forward)", command=self.forward_selected)
        self.ctx_menu.add_separator()
        self.ctx_menu.add_command(label="✏️ Edit Pesan", command=self.start_edit_selected)
        self.ctx_menu.add_command(label="🗑️ Hapus Pesan", command=self.delete_selected)

        # Bind klik kanan (Button-2/3 di macOS & Windows)
        self.text_chat.bind("<Button-2>", self._on_right_click_chat)
        self.text_chat.bind("<Button-3>", self._on_right_click_chat)

        # Panel Kanan (Sidebar): Pengguna Online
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

        # 5. Toolbar Aksi Pesan Terpilih (Reply, Forward, Edit, Hapus)
        self.action_bar = tk.Frame(
            container,
            bg="#E2E8F0",
            padx=10,
            pady=5,
        )
        self.action_bar.pack(fill="x", pady=(8, 0))

        self.lbl_selected = tk.Label(
            self.action_bar,
            text="Klik pesan di atas untuk membalas, meneruskan, mengedit, atau menghapus.",
            bg="#E2E8F0",
            fg=ui_common.PALET["muted"],
            font=("Helvetica Neue", 10),
            anchor="w",
        )
        self.lbl_selected.pack(side="left", fill="x", expand=True)

        self.btn_reply = ttk.Button(
            self.action_bar, text="↩ Balas", style="Secondary.TButton",
            command=self.start_reply_selected, state="disabled",
        )
        self.btn_reply.pack(side="left", padx=(4, 2))

        self.btn_forward = ttk.Button(
            self.action_bar, text="↪ Teruskan", style="Secondary.TButton",
            command=self.forward_selected, state="disabled",
        )
        self.btn_forward.pack(side="left", padx=2)

        self.btn_edit = ttk.Button(
            self.action_bar, text="✏️ Edit", style="Secondary.TButton",
            command=self.start_edit_selected, state="disabled",
        )
        self.btn_edit.pack(side="left", padx=2)

        self.btn_delete = ttk.Button(
            self.action_bar, text="🗑️ Hapus", style="Secondary.TButton",
            command=self.delete_selected, state="disabled",
        )
        self.btn_delete.pack(side="left", padx=(2, 0))

        # 6. Banner Preview Reply / Edit (Tersembunyi jika tidak aktif)
        self.mode_bar = tk.Frame(
            container,
            bg="#E0F2FE",
            highlightbackground="#7DD3FC",
            highlightthickness=1,
            padx=10,
            pady=5,
        )
        self.lbl_mode = tk.Label(
            self.mode_bar,
            text="",
            bg="#E0F2FE",
            fg="#0369A1",
            font=("Helvetica Neue", 10, "bold"),
            anchor="w",
        )
        self.lbl_mode.pack(side="left", fill="x", expand=True)

        ttk.Button(
            self.mode_bar,
            text="✕ Batal",
            style="Secondary.TButton",
            command=self.cancel_mode,
        ).pack(side="right")

        # 7. Baris Kirim Pesan & Lampiran Media
        kirim_bar = ttk.Frame(container)
        kirim_bar.pack(fill="x", pady=(8, 0))

        # Menu pop-up untuk tombol lampiran media
        self.media_menu = tk.Menu(self.root, tearoff=0)
        self.media_menu.add_command(label="🖼️ Kirim Gambar (.png, .jpg, .gif)", command=lambda: self.pilih_dan_kirim_media("image"))
        self.media_menu.add_command(label="🎬 Kirim Video (.mp4, .mov, .mkv)", command=lambda: self.pilih_dan_kirim_media("video"))
        self.media_menu.add_command(label="🎤 Kirim Suara / Audio (.mp3, .wav, .m4a)", command=lambda: self.pilih_dan_kirim_media("audio"))

        self.btn_media = ttk.Button(
            kirim_bar,
            text="📎 Media",
            style="Secondary.TButton",
            command=self._buka_menu_media,
            state="disabled",
        )
        self.btn_media.pack(side="left", padx=(0, 8))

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
            self.btn_media.configure(state="normal")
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
            self.btn_media.configure(state="disabled")
            self.cancel_mode()

    # ==========================================================================
    # Manajemen Mode Reply / Edit / Pilih Pesan
    # ==========================================================================

    def _update_action_buttons(self) -> None:
        """Memperbarui state tombol Balas, Teruskan, Edit, dan Hapus sesuai pesan terpilih."""
        msg = self._msg_by_id.get(self._selected_msg_id) if self._selected_msg_id else None
        if not msg or msg.get("is_system"):
            self.btn_reply.configure(state="disabled")
            self.btn_forward.configure(state="disabled")
            self.btn_edit.configure(state="disabled")
            self.btn_delete.configure(state="disabled")
            self.lbl_selected.configure(
                text="Klik pesan di atas untuk membalas, meneruskan, mengedit, atau menghapus."
            )
            return

        terhapus = bool(msg.get("deleted"))
        milik_sendiri = bool(msg.get("is_self"))
        is_media = msg.get("type") == "media"

        self.btn_reply.configure(state="normal" if not terhapus and self.conn.is_connected else "disabled")
        self.btn_forward.configure(state="normal" if not terhapus and self.conn.is_connected else "disabled")
        self.btn_edit.configure(state="normal" if milik_sendiri and not terhapus and not is_media and self.conn.is_connected else "disabled")
        self.btn_delete.configure(state="normal")

        cuplikan = self._ringkasan_pesan(msg)[:45]
        self.lbl_selected.configure(text=f"Terpilih [{msg.get('sender', '?')}]: {cuplikan}")

    def _select_message(self, msg_id: str) -> None:
        """Menandai pesan tertentu sebagai pesan aktif yang dipilih."""
        self._selected_msg_id = msg_id
        self._update_action_buttons()
        self.render_messages(scroll_to_end=False)

    def _on_right_click_chat(self, event: tk.Event) -> None:
        """Menampilkan menu konteks (Reply/Forward/Edit/Hapus) pada pesan yang diklik kanan."""
        idx = self.text_chat.index(f"@{event.x},{event.y}")
        tags = self.text_chat.tag_names(idx)
        for t in tags:
            if t.startswith("msg_"):
                msg_id = t[4:]
                self._select_message(msg_id)
                msg = self._msg_by_id.get(msg_id)
                if not msg or msg.get("is_system"):
                    return
                terhapus = bool(msg.get("deleted"))
                milik_sendiri = bool(msg.get("is_self"))
                is_media = msg.get("type") == "media"
                aktif = self.conn.is_connected

                self.ctx_menu.entryconfigure(0, state="normal" if not terhapus and aktif else "disabled")
                self.ctx_menu.entryconfigure(1, state="normal" if not terhapus and aktif else "disabled")
                self.ctx_menu.entryconfigure(3, state="normal" if milik_sendiri and not terhapus and not is_media and aktif else "disabled")
                self.ctx_menu.entryconfigure(4, state="normal")
                try:
                    self.ctx_menu.tk_popup(event.x_root, event.y_root)
                finally:
                    self.ctx_menu.grab_release()
                break

    def _ringkasan_pesan(self, msg: dict) -> str:
        """Mengembalikan ringkasan singkat satu baris dari pesan/media."""
        if msg.get("deleted"):
            return "Pesan ini telah dihapus"
        if msg.get("type") == "media":
            mk = msg.get("media_kind", "file")
            ikon = {"image": "🖼️ Gambar", "video": "🎬 Video", "audio": "🎤 Suara"}.get(mk, "📎 Berkas")
            return f"{ikon}: {msg.get('filename', 'media')}"
        return str(msg.get("text", ""))

    def start_reply_selected(self) -> None:
        """Mengaktifkan mode Balas (Reply) untuk pesan terpilih."""
        if not self._selected_msg_id or not self.conn.is_connected:
            return
        msg = self._msg_by_id.get(self._selected_msg_id)
        if not msg or msg.get("deleted") or msg.get("is_system"):
            return

        self._edit_target_id = None
        snippet = self._ringkasan_pesan(msg)[:60]
        self._reply_target = {
            "id": msg["id"],
            "sender": msg["sender"],
            "snippet": snippet,
        }
        self.lbl_mode.configure(text=f"↩ Membalas {msg['sender']}: \"{snippet}\"")
        self.mode_bar.pack(fill="x", pady=(6, 0), before=self.entry_msg.master)
        self.entry_msg.focus_set()

    def start_edit_selected(self) -> None:
        """Mengaktifkan mode Edit untuk pesan teks milik sendiri."""
        if not self._selected_msg_id or not self.conn.is_connected:
            return
        msg = self._msg_by_id.get(self._selected_msg_id)
        if not msg or not msg.get("is_self") or msg.get("deleted") or msg.get("type") == "media":
            return

        self._reply_target = None
        self._edit_target_id = msg["id"]
        self.lbl_mode.configure(text=f"✏️ Mengedit pesan Anda: \"{msg.get('text', '')[:50]}\"")
        self.mode_bar.pack(fill="x", pady=(6, 0), before=self.entry_msg.master)
        self.var_msg.set(msg.get("text", ""))
        self.entry_msg.focus_set()
        self.entry_msg.icursor(tk.END)

    def cancel_mode(self) -> None:
        """Membatalkan mode Reply atau mode Edit."""
        self._reply_target = None
        self._edit_target_id = None
        self.mode_bar.pack_forget()

    def forward_selected(self) -> None:
        """Membuka dialog pilih tujuan untuk meneruskan (Forward) pesan atau media."""
        if not self._selected_msg_id or not self.conn.is_connected:
            return
        msg = self._msg_by_id.get(self._selected_msg_id)
        if not msg or msg.get("deleted") or msg.get("is_system"):
            return

        dlg = tk.Toplevel(self.root)
        dlg.title("Teruskan Pesan (Forward)")
        dlg.geometry("340x320")
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.configure(bg=ui_common.PALET["bg"])

        tk.Label(
            dlg,
            text="Pilih tujuan penerusan pesan:",
            bg=ui_common.PALET["bg"],
            fg=ui_common.PALET["header_bg"],
            font=("Helvetica Neue", 11, "bold"),
            padx=12,
            pady=10,
        ).pack(fill="x")

        lb = tk.Listbox(
            dlg,
            bg="#FFFFFF",
            fg=ui_common.PALET["text"],
            font=("Helvetica Neue", 11),
            selectbackground=ui_common.PALET["accent"],
            selectforeground="#FFFFFF",
        )
        lb.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        lb.insert(tk.END, "📢 Semua (Chat Publik)")
        nick_saya = self.var_nick.get().strip().lower()
        for u in self._online_users:
            if u.lower() != nick_saya:
                lb.insert(tk.END, f"🔒 PM ke: {u}")
        lb.selection_set(0)

        def kirim_forward() -> None:
            sel = lb.curselection()
            if not sel:
                return
            item = lb.get(sel[0])
            target = None if item.startswith("📢") else item.replace("🔒 PM ke: ", "", 1)

            if msg.get("type") == "media" and msg.get("local_path") and Path(msg["local_path"]).exists():
                try:
                    self.conn.send_media(
                        msg["local_path"],
                        caption=msg.get("text", ""),
                        target=target,
                        forwarded=True,
                    )
                except ValueError as e:
                    messagebox.showerror("Gagal Teruskan Media", str(e), parent=dlg)
            else:
                self.conn.send_chat(
                    msg.get("text", ""),
                    target=target,
                    forwarded=True,
                )
            dlg.destroy()

        btn_row = ttk.Frame(dlg, padding=(12, 0, 12, 12))
        btn_row.pack(fill="x")
        ttk.Button(btn_row, text="Batal", style="Secondary.TButton", command=dlg.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(btn_row, text="↪ Teruskan", style="Accent.TButton", command=kirim_forward).pack(side="right")

    def delete_selected(self) -> None:
        """Menghapus pesan (Hapus untuk semua jika milik sendiri, atau hapus di layar lokal)."""
        if not self._selected_msg_id:
            return
        msg = self._msg_by_id.get(self._selected_msg_id)
        if not msg or msg.get("is_system"):
            return

        if msg.get("is_self") and not msg.get("deleted") and self.conn.is_connected:
            hapus_semua = messagebox.askyesnocancel(
                "Hapus Pesan",
                "Pilih cara menghapus pesan ini:\n\n"
                "• Yes: Hapus untuk semua orang (tarik pesan)\n"
                "• No: Hapus di layar saya saja\n"
                "• Cancel: Batal",
                parent=self.root,
            )
            if hapus_semua is None:
                return
            if hapus_semua:
                self.conn.delete_message(msg["id"])
                return

        # Hapus dari tampilan layar lokal saja
        self._messages = [m for m in self._messages if m["id"] != msg["id"]]
        self._msg_by_id.pop(msg["id"], None)
        self._selected_msg_id = None
        self._update_action_buttons()
        self.render_messages(scroll_to_end=False)

    # ==========================================================================
    # Pengiriman & Pembukaan Media (Gambar, Video, Suara)
    # ==========================================================================

    def _buka_menu_media(self) -> None:
        """Menampilkan menu pilihan jenis media (Gambar, Video, Suara)."""
        try:
            x = self.btn_media.winfo_rootx()
            y = self.btn_media.winfo_rooty() - 80
            self.media_menu.tk_popup(x, y)
        finally:
            self.media_menu.grab_release()

    def pilih_dan_kirim_media(self, kategori: str) -> None:
        """Membuka dialog pilih berkas media lalu mengirimnya melalui ChatConnection."""
        if not self.conn.is_connected:
            return

        if kategori == "image":
            title = "Pilih Gambar untuk Dikirim"
            types = [("Gambar", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("Semua File", "*.*")]
        elif kategori == "video":
            title = "Pilih Video untuk Dikirim"
            types = [("Video", "*.mp4 *.mov *.mkv *.avi *.webm *.m4v"), ("Semua File", "*.*")]
        else:
            title = "Pilih Suara / Audio untuk Dikirim"
            types = [("Audio / Suara", "*.mp3 *.wav *.m4a *.ogg *.aac *.flac"), ("Semua File", "*.*")]

        file_path = filedialog.askopenfilename(parent=self.root, title=title, filetypes=types)
        if not file_path:
            return

        # Cek jika kotak input diawali '/pm <target>' untuk kirim media secara privat
        teks_input = self.var_msg.get().strip()
        target = None
        caption = teks_input
        if teks_input.lower().startswith("/pm "):
            parts = teks_input.split(maxsplit=2)
            if len(parts) >= 2:
                target = parts[1].strip()
                caption = parts[2].strip() if len(parts) >= 3 else ""

        try:
            self.conn.send_media(
                file_path,
                caption=caption,
                target=target,
                reply_to=self._reply_target,
            )
            self.var_msg.set("")
            self.cancel_mode()
        except ValueError as e:
            messagebox.showwarning("Ukuran File Terlalu Besar", str(e), parent=self.root)
        except OSError as e:
            messagebox.showerror("Gagal Membaca File", f"Tidak dapat membaca berkas:\n{e}", parent=self.root)

    def _simpan_media_lokal(self, pkt: dict) -> Path | None:
        """Menyimpan payload base64 media yang diterima ke folder downloads_chat/."""
        raw_b64 = pkt.get("data_b64")
        if not raw_b64:
            return None
        nama_asli = Path(pkt.get("filename", "media.bin")).name
        nama_unik = f"{pkt.get('id', 'file')}_{nama_asli}"
        dest = self._download_dir / nama_unik
        try:
            dest.write_bytes(base64.b64decode(raw_b64))
            return dest
        except Exception:
            return None

    def _buka_media_eksternal(self, path_str: str) -> None:
        """Membuka/memutar file gambar, video, atau suara dengan aplikasi default OS."""
        path = Path(path_str)
        if not path.exists():
            messagebox.showerror("Berkas Tidak Ditemukan", f"File tidak ditemukan:\n{path}", parent=self.root)
            return
        try:
            sistem = platform.system()
            if sistem == "Darwin":
                subprocess.Popen(["open", str(path)])
            elif sistem == "Windows":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as e:
            messagebox.showerror("Gagal Membuka Media", f"Tidak dapat membuka berkas:\n{e}", parent=self.root)

    # ==========================================================================
    # Render & Manajemen Area Percakapan
    # ==========================================================================

    def _tambah_record_pesan(self, msg: dict) -> None:
        """Menambahkan record pesan terstruktur ke memori dan merender ulang."""
        self._messages.append(msg)
        self._msg_by_id[msg["id"]] = msg
        self.render_messages()

    def render_messages(self, scroll_to_end: bool = True) -> None:
        """Merender seluruh pesan (termasuk reply, forward, media, edit, hapus, & filter cari)."""
        kata = self.var_search.get().strip().lower()
        self._image_refs.clear()

        self.text_chat.configure(state="normal")
        self.text_chat.delete("1.0", tk.END)

        for msg in self._messages:
            gabungan_cari = f"{msg.get('sender', '')} {msg.get('text', '')} {msg.get('filename', '')}".lower()
            if kata and kata not in gabungan_cari:
                continue

            msg_id = msg["id"]
            msg_tag = f"msg_{msg_id}"
            tags_baris = [msg_tag]
            if msg_id == self._selected_msg_id:
                tags_baris.append("selected_msg")

            # Bind klik kiri pada tag pesan agar mudah dipilih (terutama di macOS)
            self.text_chat.tag_bind(msg_tag, "<Button-1>", lambda _e, mid=msg_id: self._select_message(mid))

            ts = msg.get("ts", "")

            if msg.get("is_system"):
                tag_sys = msg.get("sys_tag", "system")
                self.text_chat.insert(tk.END, f"[{ts}] {msg.get('text', '')}\n", (tag_sys, msg_tag))
                continue

            # Header baris: [HH:MM:SS] Pengirim (atau Saya / Bisikan)
            is_self = bool(msg.get("is_self"))
            target = msg.get("target")
            sender_label = "Saya" if is_self else msg.get("sender", "anonim")

            if target:
                header_text = f"[{ts}] [Bisikan {'ke ' + target if is_self else 'dari ' + sender_label}] "
                header_tag = "pm"
            elif is_self:
                header_text = f"[{ts}] [Saya] "
                header_tag = "self"
            else:
                header_text = f"[{ts}] [{sender_label}] "
                header_tag = None

            # Jika pesan dihapus
            if msg.get("deleted"):
                self.text_chat.insert(tk.END, header_text, tuple(t for t in (header_tag, *tags_baris) if t))
                self.text_chat.insert(tk.END, "🚫 Pesan ini telah dihapus\n", ("deleted", *tags_baris))
                continue

            # Jika hasil Forward
            if msg.get("forwarded"):
                self.text_chat.insert(tk.END, f"[{ts}] ↪ Diteruskan\n", ("forwarded", *tags_baris))

            # Jika hasil Reply
            reply = msg.get("reply_to")
            if isinstance(reply, dict):
                self.text_chat.insert(
                    tk.END,
                    f"   ┌ Membalas {reply.get('sender', '?')}: \"{reply.get('snippet', '')}\"\n",
                    ("reply_quote", *tags_baris),
                )

            # Isi pesan atau Media
            if msg.get("type") == "media":
                mk = msg.get("media_kind", "file")
                ikon = {"image": "🖼️ Gambar", "video": "🎬 Video", "audio": "🎤 Suara"}.get(mk, "📎 Berkas")
                fn = msg.get("filename", "media")
                sz = format_ukuran(int(msg.get("size", 0)))

                self.text_chat.insert(tk.END, header_text, tuple(t for t in (header_tag, *tags_baris) if t))
                self.text_chat.insert(tk.END, f"[{ikon}] {fn} ({sz}) ", ("media", *tags_baris))

                local_path = msg.get("local_path")
                if local_path:
                    btn_label = "▶ Putar" if mk in ("video", "audio") else "🔍 Buka"
                    btn = tk.Button(
                        self.text_chat,
                        text=btn_label,
                        font=("Helvetica Neue", 9, "bold"),
                        bg="#E0F2FE",
                        fg="#0369A1",
                        relief="flat",
                        cursor="hand2",
                        padx=6,
                        pady=1,
                        command=lambda p=local_path: self._buka_media_eksternal(p),
                    )
                    self.text_chat.window_create(tk.END, window=btn)
                self.text_chat.insert(tk.END, "\n", tuple(tags_baris))

                # Preview gambar inline untuk PNG/GIF yang didukung native tk.PhotoImage
                if mk == "image" and local_path and Path(local_path).suffix.lower() in (".png", ".gif"):
                    try:
                        img = tk.PhotoImage(file=str(local_path))
                        w = img.width()
                        if w > 240:
                            faktor = max(2, w // 240)
                            img = img.subsample(faktor, faktor)
                        self._image_refs.append(img)
                        self.text_chat.insert(tk.END, "   ", tuple(tags_baris))
                        self.text_chat.image_create(tk.END, image=img)
                        self.text_chat.insert(tk.END, "\n", tuple(tags_baris))
                    except tk.TclError:
                        pass

                if msg.get("text"):
                    self.text_chat.insert(tk.END, f"   {msg['text']}\n", tuple(tags_baris))
            else:
                self.text_chat.insert(tk.END, header_text, tuple(t for t in (header_tag, *tags_baris) if t))
                self.text_chat.insert(tk.END, msg.get("text", ""), tuple(tags_baris))
                if msg.get("edited"):
                    self.text_chat.insert(tk.END, " (diedit)", ("edited_tag", *tags_baris))
                self.text_chat.insert(tk.END, "\n", tuple(tags_baris))

        if kata:
            self._highlight_kata(kata)

        self.text_chat.configure(state="disabled")
        if scroll_to_end:
            self.text_chat.see(tk.END)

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

    def _isi_pm_dari_daftar(self, _event=None) -> None:
        """Mengisi kotak input pesan dengan '/pm <nama> ' saat user diklik di sidebar."""
        pilihan = self.list_users.curselection()
        if not pilihan:
            return
        nama = self.list_users.get(pilihan[0])
        self.var_msg.set(f"/pm {nama} ")
        self.entry_msg.focus_set()
        self.entry_msg.icursor(tk.END)

    # ==========================================================================
    # Koneksi & Pengiriman Pesan
    # ==========================================================================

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
        """Mengirim pesan chat (normal, reply, PM, atau hasil edit) ke server."""
        if not self.conn.is_connected:
            return

        teks = self.var_msg.get().strip()
        if not teks:
            return

        self.var_msg.set("")

        # Mode Edit Pesan
        if self._edit_target_id:
            target_id = self._edit_target_id
            self.cancel_mode()
            self.conn.edit_message(target_id, teks)
            return

        # Perintah keluar
        if teks.lower() == "/keluar":
            self.cancel_mode()
            self.disconnect_server()
            return

        # Perintah /online tetap pakai jalur teks standar
        if teks.lower() in ("/online", "/users", "/siapa"):
            self.conn.send(teks)
            return

        # Perintah /pm <target> <pesan> -> gunakan paket terstruktur agar mendukung reply/edit/hapus
        if teks.lower().startswith("/pm ") or teks.lower().startswith("/w "):
            parts = teks.split(maxsplit=2)
            if len(parts) < 3 or not parts[2].strip():
                self._tambah_sistem("[SERVER] Format salah! Gunakan: /pm <nickname> <pesan>", "system")
                return
            self.conn.send_chat(parts[2].strip(), target=parts[1].strip(), reply_to=self._reply_target)
            self.cancel_mode()
            return

        # Pesan chat publik terstruktur (mendukung reply_to, edit, hapus)
        self.conn.send_chat(teks, reply_to=self._reply_target)
        self.cancel_mode()

    def _tambah_sistem(self, teks: str, tag: str = "system") -> None:
        """Menambahkan pesan sistem/error ke riwayat pesan."""
        msg_id = f"sys_{len(self._messages)}_{datetime.now().strftime('%H%M%S%f')}"
        self._tambah_record_pesan({
            "id": msg_id,
            "ts": datetime.now().strftime("%H:%M:%S"),
            "is_system": True,
            "sys_tag": tag,
            "text": teks,
        })

    def clear_chat(self) -> None:
        """Membersihkan tampilan area percakapan dan riwayat lokal."""
        self._messages.clear()
        self._msg_by_id.clear()
        self._selected_msg_id = None
        self._update_action_buttons()
        self.render_messages()

    def save_history(self) -> None:
        """Menyimpan riwayat percakapan saat ini ke berkas .txt."""
        if not self._messages:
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
                for m in self._messages:
                    ts = m.get("ts", "")
                    if m.get("is_system"):
                        f.write(f"[{ts}] {m.get('text', '')}\n")
                    elif m.get("deleted"):
                        f.write(f"[{ts}] [{m.get('sender', '?')}] <Pesan dihapus>\n")
                    else:
                        isi = self._ringkasan_pesan(m)
                        f.write(f"[{ts}] [{m.get('sender', '?')}] {isi}\n")
            messagebox.showinfo("Berhasil", f"Riwayat berhasil disimpan ke:\n{path}", parent=self.root)
        except OSError as e:
            messagebox.showerror("Gagal Menyimpan", f"Tidak dapat menyimpan berkas:\n{e}", parent=self.root)

    def _update_users_list(self, daftar: list[str]) -> None:
        """Memperbarui Listbox pengguna online pada sidebar kanan."""
        self._online_users = list(daftar)
        self.list_users.delete(0, tk.END)
        for u in daftar:
            self.list_users.insert(tk.END, u)

    def _proses_paket(self, pkt: dict) -> None:
        """Memproses paket JSON terstruktur ('chat', 'pm', 'media', 'edit', 'delete')."""
        jenis = pkt.get("type", "chat")
        nick_saya = self.var_nick.get().strip().lower()
        ts = datetime.now().strftime("%H:%M:%S")

        if jenis in ("chat", "pm", "media"):
            sender = pkt.get("sender", "anonim")
            local_path = None
            if jenis == "media":
                saved = self._simpan_media_lokal(pkt)
                local_path = str(saved) if saved else None

            record = {
                "id": pkt.get("id", ""),
                "ts": ts,
                "type": jenis,
                "sender": sender,
                "is_self": sender.lower() == nick_saya,
                "target": pkt.get("target"),
                "text": pkt.get("text", ""),
                "reply_to": pkt.get("reply_to"),
                "forwarded": bool(pkt.get("forwarded")),
                "edited": False,
                "deleted": False,
                "media_kind": pkt.get("media_kind"),
                "filename": pkt.get("filename"),
                "size": pkt.get("size", 0),
                "local_path": local_path,
            }
            self._tambah_record_pesan(record)

        elif jenis == "edit":
            msg_id = pkt.get("id", "")
            msg = self._msg_by_id.get(msg_id)
            if msg:
                msg["text"] = pkt.get("text", "")
                msg["edited"] = True
                self.render_messages(scroll_to_end=False)

        elif jenis == "delete":
            msg_id = pkt.get("id", "")
            msg = self._msg_by_id.get(msg_id)
            if msg:
                msg["deleted"] = True
                msg["text"] = ""
                if self._selected_msg_id == msg_id:
                    self._update_action_buttons()
                self.render_messages(scroll_to_end=False)

    def drain_events(self) -> None:
        """Menguras antrean event dari ChatConnection tanpa memblokir GUI."""
        while True:
            try:
                kind, payload = self.conn.events.get_nowait()
            except queue.Empty:
                break

            if kind == "connected":
                self._set_connected_ui(True, payload)
                self._tambah_sistem(f"Terhubung ke server {payload}", "system")
            elif kind == "sent":
                if not payload.startswith("/"):
                    self._tambah_record_pesan({
                        "id": f"local_{len(self._messages)}",
                        "ts": datetime.now().strftime("%H:%M:%S"),
                        "type": "chat",
                        "sender": self.var_nick.get().strip() or "Saya",
                        "is_self": True,
                        "text": payload,
                    })
            elif kind == "packet":
                self._proses_paket(payload)
            elif kind == "received":
                if payload.startswith("*** ") or payload.startswith("[SERVER]"):
                    self._tambah_sistem(payload, "system")
                else:
                    # Fallback pesan teks biasa dari client CLI
                    sender = "Lain"
                    isi = payload
                    if payload.startswith("[") and "] " in payload:
                        idx = payload.find("] ")
                        sender = payload[1:idx]
                        isi = payload[idx + 2:]
                    self._tambah_record_pesan({
                        "id": f"raw_{len(self._messages)}_{datetime.now().strftime('%H%M%S%f')}",
                        "ts": datetime.now().strftime("%H:%M:%S"),
                        "type": "chat",
                        "sender": sender,
                        "is_self": False,
                        "text": isi,
                    })
            elif kind == "users":
                self._update_users_list(payload)
            elif kind == "disconnected":
                self._set_connected_ui(False)
                self._update_users_list([])
                self._tambah_sistem(f"Terputus: {payload}", "system")
            elif kind == "error":
                self._tambah_sistem(f"[ERROR] {payload}", "error")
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
