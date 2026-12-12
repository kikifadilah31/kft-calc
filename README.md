# kft-calc

Library perhitungan struktur beton (jembatan) dengan laporan perhitungan otomatis.
Python menghitung, Jinja2 menyisipkan hasil ke template, dan Typst merender laporan PDF
(atau file `.typ`) lengkap dengan rujukan pasal standar di setiap persamaan.

> **Penting.** Hasil program adalah alat bantu. Setiap laporan wajib diperiksa insinyur
> yang berwenang sebelum dipakai untuk desain; kolom *Checked by* pada laporan wajib diisi.

## Modul

| Modul | Lingkup | Standar | Antarmuka | Dokumentasi |
|---|---|---|---|---|
| `confinement` | Tulangan confinement pier bundar (zona sendi plastis) | AASHTO LRFD 5.11.4.1.4, 5.6.4.6, 5.11.4.1.5 | CLI + UI | docstring `core.py` |
| `punching_shear` | Punching shear pilecap akibat reaksi tiang (sudut, tepi, dalam) | AASHTO LRFD 2020, 5.12.8.6.3 | CLI + UI | docstring `core.py` |
| `box_girder` | Kapasitas penampang box girder prategang satu sel (lentur, geser, torsi), satu penampang atau batch seluruh stationing | AASHTO LRFD 2020 | UI | [README box girder](kft_calc/modules/box_girder/README.md) |

## Instalasi untuk pengguna

Aplikasi dipasang sekali (butuh internet), lalu berjalan **lokal di PC tanpa internet**: antarmuka
terbuka sebagai jendela aplikasi di komputer sendiri, dan laporan PDF dikompilasi oleh paket Python
`typst` yang ikut terpasang. Tidak perlu memasang Python, Typst, LaTeX, atau git secara terpisah.

### Cara termudah: `run_kft_calc.bat`

1. Pasang [uv](https://docs.astral.sh/uv/) sekali. Di PowerShell:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

2. Unduh [`run_kft_calc.bat`](run_kft_calc.bat), simpan di mana saja, lalu klik dua kali.
3. Pilih **[2] Pasang / perbarui** saat pertama kali. uv mengunduh Python dan semua paket yang
   dibutuhkan.
4. Berikutnya pilih **[1] Jalankan**, lalu pilih modul. Setiap modul terbuka sebagai jendela aplikasi
   tersendiri (tutup jendelanya untuk keluar). Jendela memakai Microsoft Edge WebView2, yang sudah
   ada di Windows 10/11. Tambahkan `--browser` (misalnya `kft-calc ui confinement --browser`) untuk
   membukanya di tab browser.

| Menu | Fungsi | Internet |
|---|---|---|
| [1] Jalankan | buka aplikasi versi terpasang | tidak perlu |
| [2] Pasang / perbarui | pasang atau ganti ke versi terbaru | perlu |
| [3] Versi tertentu | pasang versi bertag, misalnya `v0.2.0` | perlu |
| [4] Sekali jalan | jalankan tanpa memasang permanen | perlu |

### Lewat terminal

| Cara | Perintah |
|---|---|
| Pasang permanen (tanpa git) | `uv tool install "kft-calc @ https://github.com/kikifadilah31/kft-calc/archive/refs/heads/main.zip"` |
| Pasang versi tertentu | `uv tool install "kft-calc @ https://github.com/kikifadilah31/kft-calc/archive/refs/tags/v0.2.0.zip"` |
| Perbarui | ulangi perintah pasang dengan `--force` |
| Sekali jalan | `uvx --from https://github.com/kikifadilah31/kft-calc/archive/refs/heads/main.zip kft-calc ui box-girder` |
| Hapus | `uv tool uninstall kft-calc` |

Setelah terpasang:

| Perintah | Fungsi |
|---|---|
| `kft-calc ui box-girder` | box girder (satu penampang dan batch) |
| `kft-calc ui punching-shear` | punching shear pilecap |
| `kft-calc ui confinement` | confinement pier bundar |
| `kft-calc confinement calculate --help` | confinement dari baris perintah (juga `batch`) |
| `kft-calc punching-shear calculate --help` | punching shear dari baris perintah (juga `batch`) |
| `kft-calc version` | versi terpasang |

Opsi `--port 8600` memakai port lain bila 8501 sudah terpakai. Laporan diberi nama
`<modul>_<ID elemen>_<tanggal>.pdf` (atau `.typ` bila format `typ` dipilih).

### Masalah umum

| Gejala | Penyelesaian |
|---|---|
| `uv belum terpasang` | pasang uv (langkah 1), lalu buka ulang jendela |
| `kft-calc` tidak dikenali setelah pasang | tutup dan buka ulang terminal (PATH diperbarui oleh `uv tool update-shell`) |
| Jendela tidak muncul | jalankan dengan `--browser`, lalu buka alamat yang tertulis di konsol (box girder `http://localhost:8502`, confinement `8503`, punching shear `8504`) |
| Port sudah terpakai | tutup jendela aplikasi lain, atau `kft-calc ui box-girder --port 8600` |
| Laporan tanpa logo | normal pada versi publik; kotak logo di kop laporan dibiarkan kosong |

## Pengembangan

```powershell
uv sync
```

```powershell
uv run kft-calc ui box-girder
```

### Struktur

```
kft_calc/
├── __init__.py          PACKAGE_ROOT, ASSETS_DIR, OutputFormat, build_output_filename
├── shared/              renderer.py (Jinja2 -> Typst -> PDF), svg.py (gambar), ui_help.py
├── cli.py, launcher.py  perintah `kft-calc` dan peluncur UI (NiceGUI)
├── assets/              template.typ (kop, custom-eq), logo opsional
└── modules/
    ├── confinement/     core.py, cli.py, ui.py, report.typ
    ├── punching_shear/  core.py, cli.py, ui.py, report.typ
    └── box_girder/      core.py, figures.py, context.py, ui.py, report.typ, batch*.py
tests/                   pytest per modul
docs/                    gambar contoh dokumentasi
run_kft_calc.bat         wizard pemasangan dan peluncur untuk pengguna Windows
```

Semua antarmuka menampilkan **gambar notasi** yang digambar dari nilai input saat ini (posisi
tiang dan penampang kritis punching shear, penampang dan spiral confinement, dimensi dan tendon
box girder), dan setiap input punya ikon **?** berisi arti, satuan, dan asal ukurnya. Gambar
notasi yang sama juga dimuat di laporan PDF.

**Simpan dan muat input.** Di atas input setiap modul ada panel *💾 Simpan / muat input*:
*Simpan input* mengunduh semua input halaman (termasuk pilihan input manual, tabel tendon box
girder, dan kop laporan) ke file `.json`; saat ada revisi, unggah file itu di *Muat input*, ubah
yang perlu, lalu klik **Hitung**. Input yang tidak ada di file (misalnya file dari versi lama)
memakai nilai bawaan, dan file modul lain ditolak. Membaca file ini lewat CLI masih direncanakan.
Pengaturan batch box girder tidak ikut disimpan.

Setiap modul memisahkan:

- `core.py`: model input/output Pydantic dan perhitungan murni (tanpa I/O).
- `cli.py` / `ui.py`: antarmuka Typer dan NiceGUI.
- `report.typ`: template laporan. Tidak ada perhitungan di Typst; semua angka dari Python.

### Tes dan aturan

```powershell
uv run pytest -q
```

```powershell
uv run ruff check kft_calc tests
```

Aturan utama (dokumen internal PRD):

- **Tanpa rumus tebakan.** Setiap rumus, konstanta, dan batas berasal dari dokumen verifikasi dan
  dicek ke standar; bila ambigu, ditanyakan dulu.
- **Ketertelusuran.** Setiap persamaan di laporan diberi pasal atau nomor persamaan
  (`#custom-eq` di `template.typ`).
- **Validasi input** dengan Pydantic; nilai di luar batas standar ditolak atau diberi peringatan.

### Jangan di-commit

- `code_reference/`: PDF standar AASHTO berlisensi, hanya untuk verifikasi lokal (sudah di
  `.gitignore`).
- Data proyek atau klien (misalnya CSV model), di repo mana pun.
- `__pycache__/` dan `*.pyc`.

## Issue terbuka

Daftar pekerjaan yang belum didukung ada di tab *Issues* GitHub. Saat ini semuanya untuk
modul box girder; lihat [README box girder](kft_calc/modules/box_girder/README.md#issue-terbuka).
