"""
ui_common.py
Modul Tema, Helper Widget Tkinter, dan Validasi Input Bersama.

Digunakan oleh chat_server_desktop.py dan chat_client_desktop.py agar
memiliki tampilan visual yang seragam, modern, dan aman di macOS/Windows/Linux.
"""

from pathlib import Path
import tkinter as tk
from tkinter import ttk


# Palet warna sesuai spesifikasi praktikum Slide 7
PALET = {
    "header_bg": "#16324F",      # Biru tua
    "header_fg": "#FFFFFF",
    "header_sub": "#CBD5E1",
    "accent": "#1F8A9C",         # Teal
    "accent_hover": "#176F7E",
    "bg": "#F4F7FA",             # Latar terang
    "card_bg": "#FFFFFF",
    "border": "#D8E1E8",
    "text": "#1E293B",
    "muted": "#64748B",
    "online": "#1E7E34",         # Hijau status ONLINE
    "offline": "#B91C1C",        # Merah status OFFLINE
    "self_msg": "#1D4ED8",       # Biru pesan sendiri
    "pm_msg": "#7C3AED",         # Ungu pesan pribadi (bisikan)
    "sys_msg": "#475569",        # Abu-abu pesan sistem
    "err_msg": "#B91C1C",        # Merah pesan error
    "reply_msg": "#0F766E",      # Teal kutipan reply
    "fwd_msg": "#B45309",        # Amber label diteruskan
    "media_msg": "#0369A1",      # Biru laut kartu media
    "deleted_msg": "#94A3B8",    # Abu pudar pesan dihapus
    "selected_bg": "#E0F2FE",    # Latar sorotan pesan terpilih
    "highlight_bg": "#FEF08A",   # Kuning highlight pencarian riwayat
}


def setup(root: tk.Tk, title: str) -> ttk.Style:
    """
    Mengonfigurasi jendela utama dan gaya ttk modern agar tampilan rapi
    serta konsisten di macOS, Windows, dan Linux.
    """
    root.title(title)
    root.configure(bg=PALET["bg"])

    style = ttk.Style(root)
    # Gunakan tema 'clam' agar warna tombol/header/treeview patuh di macOS
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    font_utama = ("Helvetica Neue", 11)
    font_tebal = ("Helvetica Neue", 11, "bold")

    style.configure("TFrame", background=PALET["bg"])
    style.configure("Card.TFrame", background=PALET["card_bg"], relief="flat")
    style.configure("TLabel", background=PALET["bg"], foreground=PALET["text"], font=font_utama)
    style.configure("Card.TLabel", background=PALET["card_bg"], foreground=PALET["text"], font=font_utama)
    style.configure("CardTitle.TLabel", background=PALET["card_bg"], foreground=PALET["muted"], font=("Helvetica Neue", 9, "bold"))

    style.configure(
        "Accent.TButton",
        background=PALET["accent"],
        foreground="#FFFFFF",
        font=font_tebal,
        padding=(12, 6),
        borderwidth=0,
    )
    style.map(
        "Accent.TButton",
        background=[("active", PALET["accent_hover"]), ("disabled", "#94A3B8")],
        foreground=[("disabled", "#E2E8F0")],
    )

    style.configure(
        "Danger.TButton",
        background=PALET["offline"],
        foreground="#FFFFFF",
        font=font_tebal,
        padding=(12, 6),
        borderwidth=0,
    )
    style.map(
        "Danger.TButton",
        background=[("active", "#991B1B"), ("disabled", "#CBD5E1")],
        foreground=[("disabled", "#64748B")],
    )

    style.configure(
        "Secondary.TButton",
        background="#E2E8F0",
        foreground=PALET["text"],
        font=font_utama,
        padding=(10, 5),
        borderwidth=0,
    )
    style.map(
        "Secondary.TButton",
        background=[("active", "#CBD5E1"), ("disabled", "#F1F5F9")],
        foreground=[("disabled", "#94A3B8")],
    )

    style.configure(
        "Treeview",
        background=PALET["card_bg"],
        fieldbackground=PALET["card_bg"],
        foreground=PALET["text"],
        rowheight=26,
        font=font_utama,
    )
    style.configure(
        "Treeview.Heading",
        background="#E2E8F0",
        foreground=PALET["header_bg"],
        font=font_tebal,
    )

    return style


def configure_text_tags(text_widget: tk.Text) -> None:
    """Mendaftarkan tag warna standar untuk widget tk.Text (chat & log)."""
    text_widget.tag_configure("self", foreground=PALET["self_msg"], font=("Helvetica Neue", 11, "bold"))
    text_widget.tag_configure("system", foreground=PALET["sys_msg"], font=("Helvetica Neue", 10, "italic"))
    text_widget.tag_configure("pm", foreground=PALET["pm_msg"], font=("Helvetica Neue", 11, "bold"))
    text_widget.tag_configure("error", foreground=PALET["err_msg"], font=("Helvetica Neue", 11, "bold"))
    text_widget.tag_configure("reply_quote", foreground=PALET["reply_msg"], font=("Helvetica Neue", 10, "italic"))
    text_widget.tag_configure("forwarded", foreground=PALET["fwd_msg"], font=("Helvetica Neue", 10, "italic"))
    text_widget.tag_configure("media", foreground=PALET["media_msg"], font=("Helvetica Neue", 11, "bold"))
    text_widget.tag_configure("edited_tag", foreground=PALET["muted"], font=("Helvetica Neue", 9, "italic"))
    text_widget.tag_configure("deleted", foreground=PALET["deleted_msg"], font=("Helvetica Neue", 11, "italic"))
    text_widget.tag_configure("selected_msg", background=PALET["selected_bg"])
    text_widget.tag_configure("search_hit", background=PALET["highlight_bg"], foreground="#0F172A")


def append(text_widget: tk.Text, line: str, tag: str | None = None) -> None:
    """
    Helper aman untuk menambahkan satu baris teks ke widget tk.Text read-only
    lengkap dengan dukungan tag warna dan auto-scroll ke baris terbaru.
    """
    text_widget.configure(state="normal")
    teks = line if line.endswith("\n") else line + "\n"
    if tag:
        text_widget.insert(tk.END, teks, tag)
    else:
        text_widget.insert(tk.END, teks)
    text_widget.configure(state="disabled")
    text_widget.see(tk.END)


def port_number(raw: str) -> int:
    """
    Validasi ketat nomor port TCP (wajib angka bulat 1–65535).
    Melempar ValueError dengan pesan bahasa Indonesia yang jelas jika tidak valid.
    """
    bersih = raw.strip()
    if not bersih:
        raise ValueError("Nomor port tidak boleh kosong. Masukkan angka antara 1 sampai 65535.")

    try:
        nilai = int(bersih)
    except ValueError:
        raise ValueError(f"Nomor port '{raw}' tidak valid. Harus berupa angka bulat (1–65535).")

    if nilai < 1 or nilai > 65535:
        raise ValueError(f"Nomor port {nilai} di luar rentang yang diizinkan (1–65535).")

    return nilai


def data_dir() -> Path:
    """Mengembalikan direktori penyimpanan default untuk log_chat.txt dan ekspor riwayat."""
    return Path(__file__).resolve().parent
