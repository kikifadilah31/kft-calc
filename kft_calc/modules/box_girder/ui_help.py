"""
Teks bantuan (ikon ?) untuk setiap input UI box girder, satu penampang dan batch.

Hanya keterangan: arti simbol, satuan, asal ukur, dan pasal AASHTO LRFD 2020
yang sudah dipakai di core.py. Tidak ada rumus atau nilai baru di sini.
"""

from kft_calc.shared.ui_help import REPORT_HELP

HELP: dict[str, str] = {
    # ── Halaman ──
    "page": "Satu penampang: satu set gaya terfaktor, laporan PDF lengkap. "
            "Batch: semua section x kombinasi dari 3 CSV model.",

    # ── Opsi & faktor ──
    "moment_sign": "Arah momen terfaktor. Negatif (di atas pilar): pelat atas tarik, "
                   "pelat bawah tekan. Positif (lapangan): pelat atas tekan. "
                   "Menentukan sisi tarik untuk A_s, d_p, d_s, dan f_cpe.",
    "segment_type": "Metode konstruksi. Prosedur geser/torsi segmental 5.12.5.3.8 "
                    "hanya tersedia untuk konstruksi segmental.",
    "shear_procedure": "Prosedur umum 5.7.3 (per web, beta-theta dari eps_s) atau "
                       "prosedur segmental 5.12.5.3.8 (seluruh box, theta 45 derajat). "
                       "Prosedur segmental tidak meninjau 5.7.3.5.",
    "phi_flexure_max": "Batas atas phi lentur. phi dihitung dari regangan tarik "
                       "eps_t (5.5.4.2), minimum 0.75, maksimum nilai ini.",
    "phi_v": "Faktor tahanan geser dan torsi (5.5.4.2). Bawaan 0.90 untuk beton "
             "normal; pakai nilai lain sesuai jenis konstruksi bila perlu.",
    "phi_c": "Faktor tahanan aksial, dipakai pada suku N_u/phi_c di Pers. "
             "5.7.3.5-1 (tulangan longitudinal akibat geser).",

    # ── Material ──
    "fc": "Kuat tekan beton f'c (MPa). Menentukan alpha1, beta1 (5.6.2.2), "
          "modulus E_c, dan batas geser.",
    "fpe": "Tegangan efektif tendon setelah semua kehilangan (MPa). Dipakai "
           "untuk tendon yang kolom f_pe-nya kosong di tabel tendon. "
           "Metode pendekatan lentur mensyaratkan f_pe >= 0.5 f_pu (5.6.3.1.1).",
    "fy": "Kuat leleh tulangan non-prategang dan sengkang (MPa), maksimum 420 MPa "
          "pada program ini.",
    "fpu": "Kuat tarik strand (MPa). Kompatibilitas regangan (kurva strand PCI) "
           "hanya berlaku untuk f_pu = 1860 MPa.",
    "fpy_ratio": "Rasio f_py/f_pu, menentukan faktor k pada f_ps (5.6.3.1.1). "
                 "Strand low-relaxation: 0.90.",
    "lam": "Faktor beton ringan lambda (5.4.2.8): 1.0 untuk beton normal.",
    "wc": "Berat isi beton (kg/m3), dipakai untuk modulus elastis beton E_c.",
    "Ep": "Modulus elastis strand prategang (MPa), umumnya 197 000 MPa.",
    "Es": "Modulus elastis tulangan non-prategang (MPa), umumnya 200 000 MPa.",

    # ── Geometri ──
    "h": "Tinggi total box dari serat atas pelat atas ke serat bawah pelat bawah "
         "(mm). Lihat gambar notasi.",
    "b_top": "Lebar efektif pelat atas, dari ujung kantilever kiri ke ujung "
             "kantilever kanan (mm).",
    "t_top": "Tebal pelat atas (mm), dipakai sebagai h_f flens tekan pada momen "
             "positif.",
    "t_web": "Tebal satu web (mm), diukur tegak lurus web. Pada web miring lebar "
             "horizontalnya t_web/cos psi; geser memakai b_v = t_web.",
    "b_bot": "Lebar luar pelat bawah (mm), antara muka luar web di serat bawah.",
    "t_bot": "Tebal pelat bawah (mm), dipakai sebagai h_f flens tekan pada momen "
             "negatif.",
    "d_duct": "Diameter duct tendon di web (mm). Mengurangi tebal dinding "
              "efektif b_e untuk torsi, serta b_v atau lambda_duct pada geser "
              "(5.7.2.8, 5.7.3.3).",
    "duct_grouted": "Duct diisi grout: b_e dikurangi 1/2 diameter duct, b_v = "
                    "t_web dengan lambda_duct. Tidak di-grout: b_e dan b_v "
                    "dikurangi diameter penuh.",
    "use_b_cant": "Centang bila web miring: panjang kantilever diisi sendiri. "
                  "Tidak dicentang: web vertikal, b_kant = (b_atas - b_bawah)/2.",
    "b_cant": "Panjang kantilever tiap sisi (mm), dari ujung pelat atas ke muka "
              "luar web di serat atas.",
    "ovr_A_g": "Pakai luas penampang dari model (mis. ada haunch) alih-alih "
               "hitungan dari geometri.",
    "A_g": "Luas penampang bruto A_g (mm2) dari model.",
    "ovr_I_g": "Pakai momen inersia dari model (Ix) alih-alih hitungan geometri.",
    "I_g": "Momen inersia bruto I_g (mm4) terhadap sumbu berat, dari model (Ix).",
    "ovr_Sc": "Dengan I_g manual: y_t = I_g / Sc_top (Sc_bottom tidak dipakai). "
              "Tanpa I_g: y_t = h Sc_bottom/(Sc_top + Sc_bottom), I_g = Sc_top y_t.",
    "S_top": "Modulus penampang serat atas Sc_top = I_g / y_t (mm3), dari model.",
    "S_bot": "Modulus penampang serat bawah Sc_bottom = I_g / y_b (mm3), dari model.",
    "ovr_y_t": "Isi jarak sumbu berat dari serat atas secara manual.",
    "y_t": "Jarak sumbu berat penampang dari serat atas (mm).",
    "ovr_f_cpe": "Pakai tegangan prategang di serat tarik dari model untuk M_cr "
                 "(tulangan minimum 5.6.3.3), alih-alih P_e/A_g + P_e e y/I_g.",
    "f_cpe": "Tegangan tekan akibat prategang efektif saja di serat tarik (MPa, "
             "tekan positif), dari model.",
    "ovr_A_o": "Pakai A_o dari model alih-alih hitungan geometri torsi.",
    "A_o": "Luas yang dilingkupi lintasan aliran geser (mm2): luas di dalam garis "
           "sumbu dinding sel (garis putus biru di gambar notasi).",
    "ovr_p_h": "Pakai p_h dari model alih-alih hitungan geometri torsi.",
    "p_h": "Keliling garis sumbu sengkang tertutup / lintasan aliran geser (mm).",
    "ovr_A_cp": "Pakai A_cp dari model alih-alih hitungan geometri.",
    "A_cp": "Luas yang dilingkupi keliling luar penampang beton (mm2), untuk batas "
            "b_e <= A_cp/p_c (5.7.2.1).",
    "ovr_p_c": "Pakai p_c dari model alih-alih hitungan geometri.",
    "p_c": "Keliling luar penampang beton (mm), untuk batas b_e <= A_cp/p_c "
           "(5.7.2.1).",
    "ovr_b_e": "Pakai tebal dinding efektif dari model alih-alih hitungan.",
    "b_e": "Tebal dinding efektif untuk torsi (mm): tebal minimum dinding sel "
           "dikurangi pengaruh duct; dipakai pada T_cr = f(2 A_o b_e).",

    # ── Tendon ──
    "tendon_text": "Tempel data tendon lalu klik Terapkan. Format per baris: "
                   "'Aps <ID> <nilai>', 'yp <ID> <nilai>', opsional 'xp <ID> <nilai>' "
                   "dan 'fpe <ID> <nilai>', atau '<ID> <A_ps> <y_p> [<x_p> [<f_pe>]]'.",
    "tendon_id": "Nama tendon (bebas), untuk tabel dan laporan.",
    "tendon_A_ps": "Luas strand satu tendon (mm2), mis. 22 strand x 140 = 3080.",
    "tendon_y_p": "Jarak titik berat tendon dari SERAT ATAS (mm), positif ke "
                  "bawah. Lihat gambar asal pengukuran.",
    "tendon_x_p": "Posisi horizontal dari centerline box (mm), kiri negatif. "
                  "Opsional, hanya untuk gambar; tidak memengaruhi kapasitas.",
    "tendon_f_pe": "Tegangan efektif tendon ini (MPa); kosong = f_pe global.",

    # ── Tulangan ──
    "As_mode": "Input A_s: tulangan sisi tarik diberikan. Desain: A_s dicari "
               "sampai lentur, tulangan minimum (5.6.3.3) dan 5.7.3.5 terpenuhi.",
    "A_s": "Luas tulangan non-prategang sisi tarik total (mm2).",
    "d_s": "Jarak titik berat A_s dari serat tekan terluar (mm).",
    "bar_mode": "Berlaku untuk semua tulangan. Spasi: isi spasi, program memilih "
                "D terkecil D13-D32. Diameter: isi D, spasi dibulatkan ke bawah "
                "kelipatan 50 mm (5.10.3.1.2). Cek: isi D dan spasi, kekurangan "
                "dilaporkan NOT OK. Spasi minimum longitudinal d + max(1.5d, 38 mm) "
                "dicek eksak (bundle: d = 1.41 D).",
    "cover": "Selimut beton ke sengkang (mm). Hanya untuk sketsa penulangan, "
             "tidak memengaruhi kapasitas.",
    "n_legs": "Jumlah kaki sengkang minimum per web. Kaki dalam hanya menahan "
              "geser; torsi ditahan kaki luar.",
    "n_legs_max": "Mode spasi/diameter: kaki ditambah sampai nilai ini bila D32 / "
                  "spasi minimum tidak cukup. Tidak ditambah bila V_n,maks "
                  "terlampaui (perbesar penampang).",
    "bar_s": "Spasi tulangan kelompok ini (mm). Web A_l maksimum 450 mm.",
    "bar_D": "Diameter tulangan kelompok ini.",
    "ovr_al": "Atur sendiri pembagian A_l torsi ke pelat atas, pelat bawah, dan "
              "kedua web (jumlah 1.0). Bawaan: sebanding panjang sisi garis "
              "tengah sel. Hanya memengaruhi penulangan, bukan kapasitas.",
    "al_ratio": "Porsi A_l torsi untuk bagian ini (0-1).",
    "ovr_as": "Atur sendiri porsi A_s pelat atas yang dipasang di kantilever "
              "(momen negatif). Hanya penulangan; kapasitas memakai A_s total.",
    "As_ratio_cantilever": "Porsi A_s pelat atas di kantilever (0-1).",

    # ── Gaya ──
    "M_u": "Momen terfaktor (kN.m), nilai mutlak; arah dipilih di tab Opsi.",
    "V_u": "Gaya geser terfaktor seluruh box (kN).",
    "V_p": "Komponen gaya prategang efektif searah V_u (kN).",
    "T_u": "Momen torsi terfaktor (kN.m). T_u <= 0.25 phi T_cr boleh diabaikan "
           "(5.7.2.1).",
    "N_u": "Gaya aksial terfaktor (kN), tarik positif. Masuk ke eps_s (5.7.3.4.2), "
           "f_pc, dan 5.7.3.5-1.",

    # ── Laporan ──
    "station": "Station section, ditulis di laporan.",
    "elem": "Nomor elemen model, ditulis di laporan.",
    "part": "Ujung elemen (mis. I[1021] / J[1022]), ditulis di laporan.",
    "element_id": "Dipakai untuk nama file laporan: box_girder_<ID>_<tanggal>.pdf.",
    "client": "Nama klien di kop laporan.",
    "project": "Nama proyek di kop laporan.",
    "project_number": "Nomor proyek di kop laporan.",
    "job": "Nomor pekerjaan di kop laporan.",
    "version": "Versi dokumen di kop laporan.",
    "engineer": "Nama/inisial engineer di kop laporan.",
    "checked_by": "Pemeriksa laporan (wajib diisi).",
    "reviewer": "Reviewer laporan.",
    "output_format": "PDF siap lampir, atau file .typ (sumber Typst) untuk diedit.",
    "io_save": REPORT_HELP["io_save"],
    "io_load": REPORT_HELP["io_load"],

    # ── Batch ──
    "b_fpe": "Tegangan efektif untuk tendon yang kolom fpe-nya kosong di CSV (MPa).",
    "b_lowfpe": "Tendon dengan f_pe < 0.5 f_pu di luar batas metode pendekatan "
                "(5.6.3.1.1): abaikan tendon, tetap hitung dengan peringatan, atau "
                "lewati section.",
    "b_dsoff": "Posisi A_s: d_s = H - offset, offset = jarak titik berat A_s dari "
               "serat tarik (mm).",
    "b_cover": "Selimut beton ke sengkang (mm), untuk sketsa di laporan rinci.",
    "b_mode": "Spasi: isi spasi tiap kelompok, program memilih D. Diameter: isi D, "
              "program memilih spasi (bulat ke bawah 50 mm).",
    "up_props": "CSV satu baris per section: Station, Elem, Part, H, b_top, hf_top, "
                "b_bottom, hf_bottom, bw, be, A, Ao, Ph, Sc_top, Sc_bottom, Ix, dan "
                "per tendon 'Aps <ID>', 'yp <ID>', 'xp <ID>', 'fpe <ID>'. Satuan mm.",
    "up_forces": "CSV gaya ultimate: Elem, Load, Part, Axial, Shear-z, Torsion, "
                 "Moment-y (kN, kN.m). Moment-y positif = momen positif, Axial "
                 "tarik positif.",
    "up_sig": "CSV tegangan beban PR: Elem, Load, Part, SectionPosition (Pos-1..4), "
              "Sig-xx(Summation) dalam kN/m2, tekan negatif.",
    # ── Kop lembar gambar & laporan batch ──
    "sh_project": "Nama proyek di kop lembar gambar dan PDF ringkasan.",
    "sh_client": "Nama klien di kop.",
    "sh_project_number": "Nomor proyek di kop.",
    "sh_job": "Nomor pekerjaan di kop.",
    "sh_prefix": "Prefiks nomor gambar; lembar diberi nomor <prefiks>-01, -02, ...",
    "sh_revision": "Revisi gambar, ditulis di baris status kop.",
    "sh_version": "Versi dokumen (header laporan).",
    "sh_status": "Opsional: teks status merah di kop, mis. UNTUK DIPERIKSA. "
                 "Kosongkan bila tidak perlu (kop hanya menulis revisi).",
    "sh_date": "Tanggal di kop (bebas, mis. 06/12/2026).",
    "sh_engineer": "Nama/inisial pembuat.",
    "sh_checked": "Nama/inisial pemeriksa.",
    "sh_reviewer": "Nama/inisial yang menyetujui.",
    "dl_excel": "Envelope, ringkasan, detail, run, gaya penentu, pengaturan. Untuk "
                "ribuan run pembuatan +/- 10-30 detik.",
    "dl_pdf": "Laporan ringkasan batch (pengaturan, ringkasan, semua plot, "
              "envelope). Tahanan mengikuti 'Dasar tahanan'. +/- 10-30 detik.",
    "sh_make": "Satu halaman A4 landscape per plot batch (per bagian tulangan, "
               "spaghetti, gaya vs tahanan, rasio) dengan kop gambar, daftar "
               "tidak OK dan pengaturan. Tahanan mengikuti pilihan 'Dasar "
               "tahanan'. Pembuatan +/- 15-40 detik.",
}
