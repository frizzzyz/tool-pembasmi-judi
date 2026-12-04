#!/usr/bin/env python3
import csv
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
CARI = BASE / "tools2_carijudi"
CEK = BASE / "tools_cekjudi"
DAFTAR = CARI / "daftar_judi.txt"
HASIL = CARI / "hasil.csv"
PY = sys.executable

RESET = "\033[0m"
BOLD = "\033[1m"


def _tema_gelap():
    """Tebak latar terminal. Bisa dipaksa lewat MENU_TEMA=gelap|terang."""
    paksa = os.environ.get("MENU_TEMA", "").strip().lower()
    if paksa in ("gelap", "dark"):
        return True
    if paksa in ("terang", "light"):
        return False
    fgbg = os.environ.get("COLORFGBG", "")
    if fgbg:
        return fgbg.split(";")[-1] not in ("7", "15")
    return True


_GELAP = _tema_gelap()

RED = "\033[38;5;196m" if _GELAP else "\033[38;5;160m"
GREEN = "\033[38;5;28m"    # 4.5:1 hitam, 4.7:1 putih
AMBER = "\033[38;5;130m"   # 4.5:1 hitam, 4.7:1 putih
MUTED = "\033[38;5;243m"   # 4.6:1 hitam, 4.5:1 putih


def _enable_ansi():
    if os.name != "nt":
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetConsoleMode(k.GetStdHandle(-11), 7)
    except Exception:
        pass


def lebar():
    cols = shutil.get_terminal_size((80, 24)).columns
    return max(48, min(cols, 110))


def c(text, color):
    return f"{color}{text}{RESET}"


def judul(text):
    print()
    print(c("=" * lebar(), MUTED))
    print(c(f" {text}", BOLD))
    print(c("=" * lebar(), MUTED))


def tanya(prompt, default=""):
    suffix = f" [{default}]" if default else ""
    val = input(f"{prompt}{suffix}: ").strip()
    return val or default


def tanya_ya(prompt, default=False):
    d = "y" if default else "n"
    while True:
        val = input(f"{prompt} (y/n) [{d}]: ").strip().lower()
        if not val:
            return default
        if val in ("y", "ya", "yes"):
            return True
        if val in ("n", "tidak", "no"):
            return False
        print(c("  Jawab y atau n.", AMBER))


def tanya_angka(prompt, default, minimum=1, maksimum=64, tipe=int):
    while True:
        raw = tanya(prompt, str(default))
        try:
            val = tipe(raw)
            if minimum <= val <= maksimum:
                return val
        except ValueError:
            pass
        print(c(f"  Masukkan angka {minimum} sampai {maksimum}.", AMBER))


def tanya_pilihan(prompt, opsi, default):
    while True:
        val = tanya(prompt, default)
        if val in opsi:
            return val
        print(c(f"  Pilih salah satu: {', '.join(opsi)}.", AMBER))


def tanya_domain():
    print("Tempel domain atau URL, satu per baris.")
    print(c("Baris kosong untuk selesai. Pisah dengan spasi/koma juga boleh.", MUTED))
    hasil = []
    while True:
        try:
            baris = input("  > ").strip()
        except EOFError:
            break
        if not baris:
            break
        hasil += [x for x in re.split(r"[\s,]+", baris) if x]
    return hasil


def cek_dependency(target=(("httpx", "httpx"), ("bs4", "beautifulsoup4"))):
    hilang = []
    for mod, paket in target:
        try:
            __import__(mod)
        except ImportError:
            hilang.append(paket)
    if not hilang:
        return True
    print(c(f"  Library belum terpasang: {', '.join(hilang)}", AMBER))
    if not tanya_ya("  Pasang sekarang via pip?", True):
        return False
    print(c("  Memasang, tunggu sebentar...", MUTED))
    hasil = subprocess.run(
        [PY, "-m", "pip", "install", *hilang],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if hasil.returncode != 0:
        print(c("  Gagal memasang. Pesan terakhir:", RED))
        pesan = (hasil.stderr or hasil.stdout or "").strip().splitlines()[-5:]
        for line in pesan:
            print("   " + line)
        return False
    print(c("  Library terpasang.", GREEN))
    return True


def siapkan_file(path):
    if not path:
        return ""
    p = Path(path)
    if p.is_dir():
        print(c("  Path itu folder, isi nama filenya.", RED))
        return ""
    if p.parent and not p.parent.exists():
        if tanya_ya(f"  Folder {p.parent} belum ada, buat sekarang?", True):
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                print(c(f"  Gagal membuat folder: {e}", RED))
                return ""
        else:
            return ""
    return str(p.resolve())


def kandidat_default():
    return CARI / f"kandidat-{date.today():%Y-%m-%d}.txt"


def hitung_kandidat(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return sum(1 for line in f if line.strip() and not line.startswith("#"))
    except OSError:
        return 0


def jalan(args, cwd):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    print(c("\n  perintah: " + " ".join(str(a) for a in args), MUTED), flush=True)
    print(c("  Berjalan, Ctrl+C untuk berhenti.", MUTED), flush=True)
    mulai = time.monotonic()
    try:
        kode = subprocess.run(args, cwd=cwd, env=env).returncode
    except KeyboardInterrupt:
        print(c("\n  Dihentikan.", AMBER))
        return 130
    print(c(f"  Selesai dalam {time.monotonic() - mulai:.1f} detik.", MUTED))
    return kode


def opsi_cek():
    print(c("\n  Opsi pemeriksaan (enter = default)", MUTED))
    workers = tanya_angka("  Workers", 8, 1, 16)
    delay = tanya_angka("  Jeda antar host (detik)", 0.4, 0, 10, float)
    subs = tanya_ya("  Tampilkan subdomain pasif", False)
    subs_scan = tanya_ya("  Scan subdomain juga", False) if subs else False
    render = tanya_ya("  Render JavaScript (headless browser)", False)
    browser = "auto"
    if render:
        browser = tanya_pilihan(
            "  Browser render (auto/firefox/chrome/edge)",
            ("auto", "firefox", "chrome", "edge"),
            "auto",
        )
        if browser == "firefox":
            cek_dependency((("selenium", "selenium"),))
    use_block = DAFTAR.exists()
    if use_block:
        use_block = tanya_ya(f"  Bandingkan dengan blocklist ({DAFTAR.name})", True)
    return {
        "workers": workers, "delay": delay, "subs": subs,
        "subs_scan": subs_scan, "render": render, "browser": browser,
        "blocklist": str(DAFTAR) if use_block else "",
    }


def bangun_args_cek(domains_file, domains, opsi, csv_out, limit=""):
    args = [PY, "cek_judi.py"]
    if domains_file:
        args += ["--file", str(domains_file)]
    else:
        args += domains
    args += ["--workers", str(opsi["workers"]), "--delay", str(opsi["delay"])]
    if limit:
        args += ["--limit", str(limit)]
    if opsi["subs"]:
        args.append("--subs")
    if opsi["subs_scan"]:
        args.append("--subs-scan")
    if opsi["render"]:
        args += ["--render", "--browser", opsi.get("browser", "auto")]
    if opsi["blocklist"]:
        args += ["--blocklist", opsi["blocklist"]]
    if csv_out:
        args += ["--csv", str(csv_out)]
    return args


def warna_verdict(verdict):
    v = verdict.upper()
    if "KUAT" in v or "DIBLOKIR" in v:
        return RED
    if any(k in v for k in ("MANUAL", "PROTEKSI", "DITOLAK", "GAGAL", "ERROR")):
        return AMBER
    return GREEN


def potong(teks, maks):
    if len(teks) <= maks:
        return teks
    return teks[:maks - 3] + "..."


def ringkasan(csv_path):
    if not csv_path or not Path(csv_path).exists():
        return
    with open(csv_path, encoding="utf-8") as f:
        baris = list(csv.DictReader(f))
    if not baris:
        return

    hitung = {}
    for r in baris:
        hitung[r["verdict"]] = hitung.get(r["verdict"], 0) + 1

    judul("Ringkasan")
    total = len(baris)
    for verdict, n in sorted(hitung.items(), key=lambda kv: -kv[1]):
        print(f"  {c(f'{n:>3}', BOLD)}  {warna_verdict(verdict)}{verdict}{RESET}")

    mencurigakan = [r for r in baris if _skor(r) >= 4]
    mencurigakan.sort(key=_skor, reverse=True)
    if mencurigakan:
        print(c("\n  Perlu perhatian:", BOLD))
        for r in mencurigakan[:15]:
            verdict = r["verdict"]
            skor = f"{r['score']:>5}"
            sisa = lebar() - 3 - 1 - 5 - 2 - len(verdict)
            domain = potong(r["domain"], max(12, sisa))
            print(f"   {domain:<{max(12, sisa)}} {c(skor, AMBER)}  "
                  f"{warna_verdict(verdict)}{verdict}{RESET}")
        if len(mencurigakan) > 15:
            print(c(f"   ... dan {len(mencurigakan) - 15} lainnya", MUTED))
    print(c(f"\n  {total} domain, hasil: {csv_path}", MUTED))


def _skor(row):
    try:
        return float(row.get("score") or 0)
    except ValueError:
        return 0


def menu_cari():
    judul("Cari website lalu simpan ke TXT")
    kata = tanya("  Kata kunci tambahan (pisah koma, kosongkan = default)")
    out = siapkan_file(tanya("  Simpan hasil ke", str(kandidat_default())))
    if not out:
        return
    args = [PY, "cari_judi.py", "--cari", "-o", out]
    for k in kata.split(","):
        if k.strip():
            args += ["--kata", k.strip()]
    if jalan(args, CARI) == 0:
        jumlah = hitung_kandidat(out)
        warna = GREEN if jumlah else AMBER
        print(c(f"\n  {jumlah} domain disimpan di: {out}", warna))


def menu_blocklist():
    judul("Perbarui blocklist publik")
    out = siapkan_file(tanya("  Simpan ke", str(DAFTAR)))
    if not out:
        return
    if jalan([PY, "cari_judi.py", "-o", out], CARI) == 0:
        print(c(f"\n  Selesai. File: {out}", GREEN))


def menu_cek(domain_list=None, dari_file=None):
    judul("Cek indikasi situs judi")
    if domain_list is None and dari_file is None:
        mode = tanya_pilihan("  1) ketik/paste domain   2) dari file", ("1", "2"), "1")
        if mode == "2":
            dari_file = tanya("  Path file domain")
            if not Path(dari_file).exists():
                print(c("  File tidak ditemukan.", RED))
                return
        else:
            domain_list = tanya_domain()
            if not domain_list:
                print(c("  Tidak ada domain.", AMBER))
                return

    if dari_file and hitung_kandidat(dari_file) == 0:
        print(c("  File tidak berisi domain.", AMBER))
        return

    if not cek_dependency():
        return

    opsi = opsi_cek()
    limit = ""
    if dari_file and tanya_ya("  Batasi jumlah domain", False):
        limit = str(tanya_angka("  Jumlah maksimal", 50, 1, 100000))
    csv_out = siapkan_file(tanya("  Simpan CSV", str(HASIL)))
    if not csv_out:
        print(c("  Dibatalkan, file CSV tidak valid.", AMBER))
        return
    args = bangun_args_cek(dari_file, domain_list, opsi, csv_out, limit)
    kode = jalan(args, CEK)
    if kode == 0:
        ringkasan(csv_out)


def menu_pipeline():
    judul("Alur lengkap: cari, simpan ke TXT, lalu cek")
    kata = tanya("  Kata kunci tambahan (pisah koma, kosongkan = default)")
    out = siapkan_file(tanya("  Simpan hasil pencarian ke",
                             str(kandidat_default())))
    if not out:
        return
    args = [PY, "cari_judi.py", "--cari", "-o", out]
    for k in kata.split(","):
        if k.strip():
            args += ["--kata", k.strip()]
    if jalan(args, CARI) != 0 or not Path(out).exists():
        print(c("  Pencarian gagal, cek log di atas.", RED))
        return

    jumlah = hitung_kandidat(out)
    if jumlah == 0:
        print(c("\n  Tidak ada kandidat ditemukan. Coba kata kunci lain.", AMBER))
        return
    print(c(f"\n  {jumlah} domain disimpan di: {out}", GREEN))
    if not tanya_ya("  Cek sekarang?", True):
        print(c("  File tersimpan. Kembali ke menu.", MUTED))
        return
    if not cek_dependency():
        return

    limit = ""
    if tanya_ya("  Batasi jumlah yang dicek", True):
        limit = str(tanya_angka("  Jumlah maksimal", min(jumlah, 50), 1, jumlah))
    opsi = opsi_cek()
    csv_out = siapkan_file(tanya("  Simpan CSV", str(HASIL)))
    if not csv_out:
        print(c("  Dibatalkan, file CSV tidak valid.", AMBER))
        return
    args = bangun_args_cek(out, None, opsi, csv_out, limit)
    if jalan(args, CEK) == 0:
        ringkasan(csv_out)


def menu():
    while True:
        judul("Tools Cek Situs Judi")
        print("  1. Cek domain (ketik/paste)")
        print("  2. Cek dari file")
        print("  3. Cari website, simpan ke TXT")
        print("  4. Perbarui blocklist publik")
        print("  5. Cari, simpan ke TXT, lalu cek")
        print("  0. Keluar")
        pilihan = tanya_pilihan("\n  Pilih", ("0", "1", "2", "3", "4", "5"), "1")

        try:
            if pilihan == "1":
                menu_cek()
            elif pilihan == "2":
                path = tanya("  Path file domain")
                if Path(path).exists():
                    menu_cek(dari_file=path)
                else:
                    print(c("  File tidak ditemukan.", RED))
            elif pilihan == "3":
                menu_cari()
            elif pilihan == "4":
                menu_blocklist()
            elif pilihan == "5":
                menu_pipeline()
            elif pilihan == "0":
                print(c("\n  Sampai jumpa.", MUTED))
                return
        except (KeyboardInterrupt, EOFError):
            print(c("\n\n  Dibatalkan. Kembali ke menu.", AMBER))
        except Exception as e:
            print(c(f"\n  Error: {type(e).__name__}: {e}", RED))

        try:
            input(c("\n  Enter untuk kembali ke menu...", MUTED))
        except EOFError:
            return


if __name__ == "__main__":
    _enable_ansi()
    try:
        menu()
    except KeyboardInterrupt:
        print()
