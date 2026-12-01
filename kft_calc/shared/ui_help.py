"""Teks bantuan UI yang dipakai bersama semua modul."""

# Informasi laporan (kop) - sama untuk semua modul
REPORT_HELP: dict[str, str] = {
    "element_id": "Dipakai untuk nama file laporan: <modul>_<ID>_<tanggal>.pdf.",
    "client": "Nama klien di kop laporan.",
    "project": "Nama proyek di kop laporan.",
    "project_number": "Nomor proyek di kop laporan.",
    "job": "Nomor pekerjaan di kop laporan.",
    "version": "Versi dokumen di kop laporan.",
    "engineer": "Nama/inisial engineer di kop laporan.",
    "checked_by": "Pemeriksa laporan (wajib diisi).",
    "reviewer": "Reviewer laporan.",
    "io_save": "Unduh semua input halaman ini (termasuk pilihan input manual dan "
               "kop laporan) ke file .json untuk dipakai lagi saat revisi.",
    "io_load": "Unggah file .json hasil Simpan input; semua input terisi kembali "
               "lalu klik Hitung. Input yang tidak ada di file memakai nilai bawaan.",
    "output_format": "PDF siap lampir, atau file .typ (sumber Typst) untuk diedit.",
}
