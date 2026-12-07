"""
chat_server_desktop.py
Aplikasi Desktop GUI Dashboard Server Chat TCP (Tkinter).
Sesuai acuan Slide 7 Praktikum Network Programming.
"""

from datetime import datetime
import queue
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from chat_core import ChatServer
import ui_common


class ServerApp:
    """Antarmuka GUI Dashboard untuk mengelola ChatServer TCP."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.style = ui_common.setup(root, "Server Chat TCP — Dashboard")
        self.root.geometry("960x640")
        self.root.minsize(820, 540)

        self.server: ChatServer | None = None
        self._after_id: str | None = None

        self._bangun_ui()
        self._set_status_ui("OFFLINE")

        # Tangani penutupan jendela agar server berhenti dengan rapi
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # Mulai polling event antrean dari worker thread
        self.poll()

    def _bangun_ui(self) -> None:
        """Membangun seluruh komponen antarmuka Dashboard Server."""
        # 1. Header Banner
        header = tk.Frame(self.root, bg=ui_common.PALET["header_bg"], padx=20, pady=14)
        header.pack(fill="x")

        tk.Label(
            header,
            text="NETWORK PROGRAMMING / SERVER — Dashboard server",
            bg=ui_common.PALET["header_bg"],
            fg=ui_common.PALET["header_fg"],
            font=("Helvetica Neue", 15, "bold"),
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            header,
            text="Kelola koneksi TCP, monitor client, dan rekam aktivitas jaringan.",
            bg=ui_common.PALET["header_bg"],
            fg=ui_common.PALET["header_sub"],
            font=("Helvetica Neue", 10),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        # Container utama
        container = ttk.Frame(self.root, padding=16)
        container.pack(fill="both", expand=True)

        # 2. Baris Kontrol (Bind address, Port TCP, Start/Stop)
        kontrol = tk.Frame(
            container,
            bg=ui_common.PALET["card_bg"],
            highlightbackground=ui_common.PALET["border"],
            highlightthickness=1,
            padx=14,
            pady=12,
        )
        kontrol.pack(fill="x", pady=(0, 12))

        tk.Label(
            kontrol,
            text="Bind address:",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["text"],
            font=("Helvetica Neue", 11, "bold"),
        ).pack(side="left")

        self.var_host = tk.StringVar(value="0.0.0.0")
        self.entry_host = ttk.Entry(kontrol, textvariable=self.var_host, width=18)
        self.entry_host.pack(side="left", padx=(6, 16))

        tk.Label(
            kontrol,
            text="Port TCP:",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["text"],
            font=("Helvetica Neue", 11, "bold"),
        ).pack(side="left")

        self.var_port = tk.StringVar(value="5050")
        self.entry_port = ttk.Entry(kontrol, textvariable=self.var_port, width=8)
        self.entry_port.pack(side="left", padx=(6, 16))

        self.btn_start = ttk.Button(
            kontrol,
            text="Start server",
            style="Accent.TButton",
            command=self.start_server,
        )
        self.btn_start.pack(side="left", padx=(0, 8))

        self.btn_stop = ttk.Button(
            kontrol,
            text="Stop server",
            style="Danger.TButton",
            command=self.stop_server,
            state="disabled",
        )
        self.btn_stop.pack(side="left")

        # 3. 3 Kartu Ringkasan (STATUS SERVER, CLIENT AKTIF, PORT TCP)
        kartu_row = ttk.Frame(container)
        kartu_row.pack(fill="x", pady=(0, 12))
        kartu_row.columnconfigure((0, 1, 2), weight=1, uniform="kartu")

        # Kartu 1: Status Server
        k1 = self._buat_kartu(kartu_row, "STATUS SERVER", 0)
        self.lbl_status = tk.Label(
            k1,
            text="OFFLINE",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["offline"],
            font=("Helvetica Neue", 16, "bold"),
            anchor="w",
        )
        self.lbl_status.pack(fill="x", pady=(4, 0))

        # Kartu 2: Client Aktif
        k2 = self._buat_kartu(kartu_row, "CLIENT AKTIF", 1)
        self.lbl_clients_count = tk.Label(
            k2,
            text="0",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["header_bg"],
            font=("Helvetica Neue", 16, "bold"),
            anchor="w",
        )
        self.lbl_clients_count.pack(fill="x", pady=(4, 0))

        # Kartu 3: Port TCP
        k3 = self._buat_kartu(kartu_row, "PORT TCP", 2)
        self.lbl_port_info = tk.Label(
            k3,
            text="5050",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["accent"],
            font=("Helvetica Neue", 16, "bold"),
            anchor="w",
        )
        self.lbl_port_info.pack(fill="x", pady=(4, 0))

        # 4. Panel Utama (2 Kolom: Kiri Tabel Client, Kanan Log Aktivitas)
        utama = ttk.Frame(container)
        utama.pack(fill="both", expand=True)
        utama.columnconfigure(0, weight=2)
        utama.columnconfigure(1, weight=3)
        utama.rowconfigure(0, weight=1)

        # Panel Kiri: Client Terhubung
        panel_kiri = tk.Frame(
            utama,
            bg=ui_common.PALET["card_bg"],
            highlightbackground=ui_common.PALET["border"],
            highlightthickness=1,
            padx=12,
            pady=12,
        )
        panel_kiri.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        tk.Label(
            panel_kiri,
            text="Client terhubung",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["header_bg"],
            font=("Helvetica Neue", 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        tree_wrap = ttk.Frame(panel_kiri)
        tree_wrap.pack(fill="both", expand=True)

        self.tree_clients = ttk.Treeview(
            tree_wrap,
            columns=("nick", "addr"),
            show="headings",
            selectmode="browse",
        )
        self.tree_clients.heading("nick", text="Nickname")
        self.tree_clients.heading("addr", text="IP : Port")
        self.tree_clients.column("nick", width=130, anchor="w")
        self.tree_clients.column("addr", width=150, anchor="w")

        tree_scroll = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree_clients.yview)
        self.tree_clients.configure(yscrollcommand=tree_scroll.set)
        self.tree_clients.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")

        # Panel Kanan: Log Aktivitas
        panel_kanan = tk.Frame(
            utama,
            bg=ui_common.PALET["card_bg"],
            highlightbackground=ui_common.PALET["border"],
            highlightthickness=1,
            padx=12,
            pady=12,
        )
        panel_kanan.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        tk.Label(
            panel_kanan,
            text="Log aktivitas",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["header_bg"],
            font=("Helvetica Neue", 12, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        log_wrap = ttk.Frame(panel_kanan)
        log_wrap.pack(fill="both", expand=True)

        self.text_log = tk.Text(
            log_wrap,
            state="disabled",
            wrap="word",
            bg="#F8FAFC",
            fg=ui_common.PALET["text"],
            font=("Menlo", 10),
            relief="flat",
            padx=8,
            pady=8,
        )
        ui_common.configure_text_tags(self.text_log)

        log_scroll = ttk.Scrollbar(log_wrap, orient="vertical", command=self.text_log.yview)
        self.text_log.configure(yscrollcommand=log_scroll.set)
        self.text_log.pack(side="left", fill="both", expand=True)
        log_scroll.pack(side="right", fill="y")

        # Footer Panel Kanan
        log_footer = tk.Frame(panel_kanan, bg=ui_common.PALET["card_bg"])
        log_footer.pack(fill="x", pady=(10, 0))

        tk.Label(
            log_footer,
            text="Log otomatis: log_chat.txt",
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["muted"],
            font=("Helvetica Neue", 9, "italic"),
        ).pack(side="left")

        ttk.Button(
            log_footer,
            text="Ekspor log",
            style="Secondary.TButton",
            command=self.export_log,
        ).pack(side="right", padx=(6, 0))

        ttk.Button(
            log_footer,
            text="Bersihkan tampilan",
            style="Secondary.TButton",
            command=self.clear_log_view,
        ).pack(side="right")

    def _buat_kartu(self, parent: ttk.Frame, judul: str, col: int) -> tk.Frame:
        """Helper membuat kartu ringkasan pada baris status."""
        padx = (0, 6) if col == 0 else ((6, 0) if col == 2 else (6, 6))
        card = tk.Frame(
            parent,
            bg=ui_common.PALET["card_bg"],
            highlightbackground=ui_common.PALET["border"],
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        card.grid(row=0, column=col, sticky="ew", padx=padx)

        tk.Label(
            card,
            text=judul,
            bg=ui_common.PALET["card_bg"],
            fg=ui_common.PALET["muted"],
            font=("Helvetica Neue", 9, "bold"),
            anchor="w",
        ).pack(fill="x")
        return card

    def _set_status_ui(self, status: str) -> None:
        """Memperbarui indikator status server dan state tombol kontrol."""
        if status == "ONLINE":
            self.lbl_status.configure(text="ONLINE", fg=ui_common.PALET["online"])
            self.btn_start.configure(state="disabled")
            self.btn_stop.configure(state="normal")
            self.entry_host.configure(state="disabled")
            self.entry_port.configure(state="disabled")
        else:
            self.lbl_status.configure(text="OFFLINE", fg=ui_common.PALET["offline"])
            self.btn_start.configure(state="normal")
            self.btn_stop.configure(state="disabled")
            self.entry_host.configure(state="normal")
            self.entry_port.configure(state="normal")

    def start_server(self) -> None:
        """Memvalidasi port dan memulai ChatServer."""
        host = self.var_host.get().strip() or "0.0.0.0"
        try:
            port = ui_common.port_number(self.var_port.get())
        except ValueError as e:
            messagebox.showerror("Port Tidak Valid", str(e), parent=self.root)
            return

        log_file = ui_common.data_dir() / "log_chat.txt"
        srv = ChatServer(host=host, port=port, log_path=log_file)
        try:
            srv.start()
        except OSError as e:
            messagebox.showerror(
                "Gagal Menjalankan Server",
                f"Tidak dapat membuka port {port} di {host}.\nDetail: {e}",
                parent=self.root,
            )
            return

        self.server = srv
        self.lbl_port_info.configure(text=str(port))
        self._set_status_ui("ONLINE")

    def stop_server(self) -> None:
        """Menghentikan ChatServer secara graceful."""
        if self.server is not None:
            self.server.stop()
            # Kuras event tersisa segera setelah stop
            self.drain_events()
            self.server = None
        self._set_status_ui("OFFLINE")

    def clear_log_view(self) -> None:
        """Membersihkan tampilan teks log di GUI tanpa menghapus file log_chat.txt."""
        self.text_log.configure(state="normal")
        self.text_log.delete("1.0", tk.END)
        self.text_log.configure(state="disabled")

    def export_log(self) -> None:
        """Mengekspor isi log aktivitas di layar ke berkas .txt pilihan user."""
        isi = self.text_log.get("1.0", tk.END).strip()
        if not isi:
            messagebox.showinfo("Info", "Belum ada log aktivitas untuk diekspor.", parent=self.root)
            return

        default_name = f"ekspor_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Ekspor Log Aktivitas",
            initialdir=str(ui_common.data_dir()),
            initialfile=default_name,
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if not path:
            return

        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(isi + "\n")
            messagebox.showinfo("Berhasil", f"Log berhasil diekspor ke:\n{path}", parent=self.root)
        except OSError as e:
            messagebox.showerror("Gagal Ekspor", f"Tidak dapat menyimpan berkas:\n{e}", parent=self.root)

    def _update_clients_table(self, clients_list: list[dict]) -> None:
        """Memperbarui tabel Treeview client terhubung dan kartu jumlah client."""
        for item in self.tree_clients.get_children():
            self.tree_clients.delete(item)

        for c in clients_list:
            self.tree_clients.insert("", tk.END, values=(c["nick"], c["addr"]))

        self.lbl_clients_count.configure(text=str(len(clients_list)))

    def drain_events(self) -> None:
        """Menguras seluruh event di antrean ChatServer tanpa memblokir GUI."""
        if self.server is None:
            return

        while True:
            try:
                kind, payload = self.server.events.get_nowait()
            except queue.Empty:
                break

            if kind == "status":
                self._set_status_ui(payload)
            elif kind == "clients":
                self._update_clients_table(payload)
            elif kind == "log":
                tag = "system" if "Server" in payload or "terputus" in payload else None
                ui_common.append(self.text_log, payload, tag=tag)
            elif kind == "error":
                ui_common.append(self.text_log, f"[ERROR] {payload}", tag="error")

    def poll(self) -> None:
        """Loop polling event-driven setiap 60 ms."""
        self.drain_events()
        self._after_id = self.root.after(60, self.poll)

    def on_close(self) -> None:
        """Menutup server secara rapi saat jendela aplikasi ditutup."""
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
        if self.server is not None:
            self.server.stop()
            self.server = None
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    ServerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
