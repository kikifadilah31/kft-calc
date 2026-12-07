# Modul box_girder

Kapasitas penampang box girder beton prategang satu sel pada **strength limit state** menurut
**AASHTO LRFD Bridge Design Specifications 2020 (9th ed.)**, satuan SI. Tersedia dua cara kerja:

- **Satu penampang**: satu set gaya terfaktor, laporan PDF lengkap dengan rujukan pasal.
- **Batch**: seluruh section (I dan J) × seluruh kombinasi beban dari CSV model, dengan envelope
  tulangan, plot sepanjang stationing, Excel, dan PDF ringkasan.

Kembali ke [README utama](../../../README.md).

> Hasil program adalah alat bantu desain dan wajib diperiksa insinyur yang berwenang.

## Daftar isi

- [Ruang lingkup](#ruang-lingkup)
- [Menjalankan](#menjalankan)
- [Satu penampang](#satu-penampang)
- [Batch](#batch)
- [Bagaimana gaya dipakai](#bagaimana-gaya-dipakai)
- [Mengapa tahanan berbeda tiap kombinasi](#mengapa-tahanan-berbeda-tiap-kombinasi)
- [Membaca plot](#membaca-plot)
- [Output](#output)
- [Keterbatasan](#keterbatasan)
- [Issue terbuka](#issue-terbuka)
- [Verifikasi dan tes](#verifikasi-dan-tes)

## Ruang lingkup

| Pemeriksaan | Pasal AASHTO 2020 |
|---|---|
| Lentur, metode pendekatan (tendon terlekat) | 5.6.3.1.1, 5.6.3.2.2 |
| Lentur, kompatibilitas regangan (bila `c/d_s > 0.6`, f_pu = 1860 MPa) | 5.6.3.2.5 |
| Faktor tahanan lentur dari regangan tarik | 5.5.4.2 |
| Tulangan minimum | 5.6.3.3 |
| Torsi boleh diabaikan | 5.7.2.1 |
| Geser dan torsi, prosedur umum (per web) | 5.7.3, 5.7.3.6 |
| Geser dan torsi, prosedur segmental (seluruh box) | 5.12.5.3.8 |
| Tulangan longitudinal akibat geser (prosedur umum) | 5.7.3.5 |
| Batas atas geser `V_n,maks` | 5.7.3.3-2 (umum), 5.12.5.3.8c (segmental) |
| Spasi dan bundle tulangan | 5.10.3.1.2, 5.10.3.1.5 |

Penampang tanpa tendon dihitung sebagai beton bertulang (A_ps = P_e = 0, φ lentur Pers. 5.5.4.2-2).

## Menjalankan

Setelah kft-calc terpasang (lihat [Instalasi untuk pengguna](../../../README.md#instalasi-untuk-pengguna)),
pilih modul *Box girder* di `run_kft_calc.bat`, atau jalankan:

```powershell
kft-calc ui box-girder
```

Aplikasi terbuka sebagai **jendela desktop** tersendiri (NiceGUI). Untuk membukanya di tab browser:
`kft-calc ui box-girder --browser`. Dari clone repo: `uv run kft-calc ui box-girder`. Butuh
Python 3.11 atau lebih baru; `uv tool install` memilihkannya otomatis.

Di header ada dua halaman, **Satu penampang** dan **Batch semua section**, serta tombol tema
gelap/terang. Isian kedua halaman tetap tersimpan selama jendela terbuka saat berpindah halaman.
Pekerjaan berat (hitung, batch, plot, Excel, PDF) berjalan di latar belakang, jadi jendela tetap
responsif. File hasil disimpan lewat dialog *Simpan sebagai* (jendela desktop) atau unduhan browser.
Modul ini tidak punya CLI perhitungan; UI adalah satu-satunya antarmuka. Nilai bawaan UI adalah
penampang contoh di dekat pilar (Station 71, 34 tendon).

## Satu penampang

Input ada di panel kiri, dikelompokkan dalam tab vertikal (Opsi, Material, Geometri, Tendon,
Tulangan, Gaya, Laporan). Arahkan kursor ke sebuah isian untuk melihat arti simbol, satuan, asal
ukur, dan pasal terkait. Panel kanan berisi **pratinjau penampang** yang ikut berubah saat input
diubah: pilihan *Dimensi* menampilkan notasi dimensi, *Tendon* menampilkan asal pengukuran y_p (dari
serat atas) dan x_p (dari centerline box); keduanya berskala dari nilai input saat ini. Lebar kedua
panel bisa digeser. Tabel tendon bisa diedit langsung, ditambah/dihapus barisnya, atau diisi dengan
menempel teks.

Tombol **Hitung** di header menampilkan hasil di bawah pratinjau. **Laporan** membuat PDF atau
`.typ` (format dipilih di tab Laporan). **Simpan** / **Buka** menyimpan dan memuat semua input halaman
ini sebagai file `.json` (termasuk checkbox input manual, tabel tendon, dan kop laporan). Format file
sama dengan UI Streamlit versi sebelumnya, jadi file lama tetap bisa dibuka. Pengaturan halaman batch
tidak ikut disimpan; CSV model tetap diunggah ulang.


- **Material**: f'c, f_y (≤ 420 MPa), f_pu, f_py/f_pu, f_pe, E_p, E_s, λ, w_c.
- **Geometri**: tinggi, lebar dan tebal pelat atas/bawah, tebal web, kantilever. Web boleh miring
  simetris (`b_cant`). Nilai dari model boleh menimpa hitungan geometri: A_g, I_g, y_t, S_c atas/bawah,
  A_o, p_h, A_cp, p_c, b_e, dan f_cpe.
- **Tendon multi-lapis**: tiap tendon punya A_ps dan `y_p` (selalu diukur **dari serat atas**),
  opsional f_pe sendiri dan `x_p` (posisi horizontal, hanya untuk gambar).
- **Gaya terfaktor yang bekerja bersamaan**: M_u dengan tandanya, V_u, V_p, T_u, N_u (tarik positif).
  Nilai bawaan UI adalah kombinasi paling berpengaruh di Station 71 dari model (E1_STR_Y000PP,
  penentu envelope batch untuk A_s pelat, A_l web, dan A_t) dengan V_p = 0 seperti pada batch, dan
  f_cpe = 13.5 MPa dari tegangan beban PR di serat atas (serat tarik momen negatif).
- **Faktor tahanan** sebagai input: φ_v (geser dan torsi), φ_c (aksial pada 5.7.3.5-1),
  batas atas φ lentur.
- **Mode A_s**: cek (A_s diberikan) atau desain (A_s dicari sampai syarat lentur, tulangan minimum,
  dan 5.7.3.5 terpenuhi).
- **Mode penulangan** `bar_mode` untuk semua tulangan:
  - `check`: D dan spasi diberikan, kekurangan dilaporkan NOT OK;
  - `spacing`: spasi diberikan, dicari D terkecil D13–D32;
  - `diameter`: D diberikan, spasi dibulatkan ke bawah kelipatan 50 mm.
  - Spasi minimum longitudinal pusat-ke-pusat `d + max(1,5 d; 38 mm)` (5.10.3.1.2; bundle:
    `d = √2 D`, 5.10.3.1.5) dicek dengan nilai eksak, tanpa pembulatan. Contoh: 2D32 minimum
    113 mm, sehingga 2D32 @125 lolos, 2D29 @100 (minimum 102,5 mm) tidak.
- **Sengkang**: jumlah kaki per web minimum (`n_legs`) dan maksimum desain (`n_legs_max`).

Output: laporan PDF atau `.typ`, gambar penampang, diagram lentur/geser/torsi, diagram kompatibilitas
regangan, sketsa penulangan, dan rekapitulasi status.

## Batch

Upload tiga CSV dari model analisis struktur. Di halaman batch, expander *Notasi kolom CSV design
properties* menunjukkan arti tiap kolom geometri pada gambar penampang.

### 1. Design properties (satu baris per section)

| Kolom | Arti | Satuan |
|---|---|---|
| `Station`, `Elem`, `Part` | identitas section; `Part` mis. `I[1001]` / `J[1002]`; Station untuk sumbu plot | - |
| `H`, `b_top`, `hf_top`, `b_bottom`, `hf_bottom` | tinggi, lebar dan tebal pelat atas/bawah | mm |
| `bw` | tebal web total (dua web); `t_web = bw/2` | mm |
| `be`, `A`, `Ao`, `Ph` | b_e torsi, A_g, A_o, p_h (menimpa hitungan geometri) | mm, mm², mm², mm |
| `Sc_top`, `Sc_bottom`, `Ix` | modulus penampang dan momen inersia | mm³, mm⁴ |
| `Aps <ID>`, `yp <ID>`, `xp <ID>`, `fpe <ID>` | per tendon; tendon dengan `Aps` 0 atau kosong diabaikan | mm², mm, mm, MPa |

### 2. Gaya ultimate (satu baris per section × kombinasi)

Kolom: `Elem`, `Load`, `Part`, `Axial`, `Shear-z`, `Torsion`, `Moment-y` dalam kN dan kN·m.
Kolom `Shear-y` dan `Moment-z` boleh ada tetapi tidak dipakai.

### 3. Tegangan prategang (beban `PR`)

Kolom: `Elem`, `Load`, `Part`, `SectionPosition` (`Pos-1` … `Pos-4`), `Sig-xx(Summation)` dalam kN/m².

### Konvensi

- `Moment-y` positif = momen positif (tarik di bawah); M_u = |Moment-y|, tandanya menentukan sisi tarik.
- `Axial` positif = tarik, dipakai sebagai N_u.
- V_u = |Shear-z|, T_u = |Torsion|, **V_p = 0**.
- f_cpe = rata-rata Sig-xx PR di dua posisi serat tarik (Pos-1/2 atas, Pos-3/4 bawah), tekan positif;
  tegangan tarik dianggap 0.
- Tendon dengan f_pe < 0,5 f_pu di luar batas metode pendekatan (5.6.3.1.1). Pilihan:
  abaikan tendon itu, tetap hitung (dengan peringatan), atau lewati section.

Pengaturan batch (material, φ, jenis konstruksi, prosedur geser/torsi, spasi atau diameter tulangan,
selimut, diameter duct, kaki sengkang) berlaku untuk semua section dan kombinasi. Semua kombinasi
dihitung dalam mode desain.

## Bagaimana gaya dipakai

- **Satu run = satu section × satu kombinasi.** M_u, V_u, T_u, dan N_u diambil dari kombinasi yang
  sama dan bekerja bersamaan. Program **tidak** menggabungkan M maks, V maks, dan T maks dari
  kombinasi berbeda.
- **Envelope per bagian tulangan** (pelat atas kantilever, pelat atas sel, pelat bawah, A_l web
  kiri/kanan, sengkang, A_t pelat atas/bawah) mengambil kebutuhan terbesar di antara semua
  kombinasi: luas untuk tulangan longitudinal, `q = A/s` untuk tulangan transversal.
- **Verifikasi tulangan envelope terpasang** menghitung ulang semua kombinasi dengan satu set
  tulangan (A_s maksimum per tanda momen, sengkang dan A_t envelope) dalam mode cek.
- Gaya dari analisis respons spektrum umumnya tidak serentak antar komponen (nilai maksimum
  masing-masing). Memakainya sebagai satu set gaya bersamaan memberi hasil konservatif.

## Mengapa tahanan berbeda tiap kombinasi

Walaupun tulangannya sama, tahanan terfaktor tiap kombinasi bisa berbeda.

| Tahanan | Bergantung pada |
|---|---|
| φM_n | tanda momen dan N_u kombinasi itu |
| φV_n | d_v, f_pc (dengan N_u), dan batas `V_n,maks` |
| φT_n | sisa kapasitas kaki sengkang setelah dipakai geser kombinasi itu |

Pada basis **hasil desain per kombinasi**, tulangan tiap kombinasi juga berbeda sehingga variasinya
lebih besar lagi.

### φT_n dan kaki sengkang

Geser dan torsi memakai kaki sengkang yang sama, sehingga φT_n dihitung dari kapasitas yang tersisa:

- A_t/s tersedia = (luas satu kaki / s) − (kebutuhan geser per kaki), minimal 0.
- Dibatasi A_t/s pelat atas dan bawah yang terpasang (tulangan torsi harus menutup sel, C5.7.3.6.2).
  Pada mode desain tanpa kebutuhan torsi, A_t pelat tidak dipasang sehingga φT_n = 0.
- φT_n = φ · 2A_o · (A_t/s) · f_y · cot θ · λ_duct (prosedur umum); prosedur segmental memakai θ = 45°.

Akibatnya:

- V_u kecil → sisa kaki besar → φT_n tinggi.
- V_u besar → sisa kaki kecil → φT_n rendah.
- V_u melebihi kapasitas kaki → φT_n = 0.

Contoh dari model sintetis di [Membaca plot](#membaca-plot) (station 50 di pilar, tulangan
terpasang sama untuk semua kombinasi):

| Kombinasi | V_u (kN) | φT_n (kN·m) | T_u (kN·m) | Status |
|---|---|---|---|---|
| K1 | 16.250 | 37.838 | 3.900 | OK (torsi boleh diabaikan) |
| E1Y | 17.938 | 37.838 | 37.600 | OK |
| E1X | 28.938 | 10.480 | 23.750 | tidak OK |

Pada E1X geser memakai sebagian besar kaki sengkang; bila geser sampai menghabiskan seluruh
kapasitas kaki, φT_n kombinasi itu menjadi 0.

### Batas atas geser V_n,maks

- Prosedur umum: 0,25 f'c b_v d_v + V_p per web (5.7.3.3-2).
- Prosedur segmental: 1,0 λ √f'c b_v d untuk seluruh box (5.12.5.3.8c).

Bila terlampaui, status sengkang menjadi *V_n,maks terlampaui – perbesar penampang* dan jumlah kaki
tidak dinaikkan, karena menambah kaki tidak menaikkan batas ini. Penyelesaiannya adalah memperbesar
penampang (misalnya menebalkan web di daerah pilar).

## Membaca plot

Gambar di bagian ini dibuat dari **model sintetis**: box menerus dua bentang 2 × 50 m dengan pilar
di station 50, delapan kombinasi biasa (K1–K8) dan dua kombinasi gempa (E1X dengan geser besar,
E1Y dengan torsi besar) yang terpusat di pilar, prosedur geser/torsi segmental. Gambar dibuat ulang
dengan `uv run python docs/box_girder/buat_gambar.py`.

Gaya grafik (hanya tampilan, bukan perhitungan) mengikuti repo
[box_girder_section_capacity](https://github.com/kikifadilah31/box_girder_section_capacity):
gaya/kebutuhan tiap kombinasi garis biru tipis transparan, tahanan/tulangan terpasang merah,
grid mayor dan minor putus-putus dengan tick mayor/minor, section kritis = lingkaran ungu (gaya)
dan silang hitam (tahanan kombinasi yang sama), dan sumbu momen dibalik (momen negatif di atas).

### Diagram per bagian tulangan

![Diagram kebutuhan dan penulangan sengkang web per station](../../../docs/box_girder/img/diagram_bagian_sengkang.svg)

- Panel atas: garis biru tua = kebutuhan envelope per station, garis merah = luas terpasang.
- Panel bawah: diameter hasil (mode spasi) atau spasi hasil (mode diameter), dengan label batang.
- Label sengkang `nDxx`: n kaki per web, misalnya `2D32`, `4D32`. Bundle dua batang ditulis `2D25` dan
  digambar dua lingkaran berdempet.
- Lingkaran ungu = status tidak OK. Penyebabnya ditulis di bawah sumbu station, misalnya
  `spasi < minimum` (luas terpasang cukup, tetapi jarak bersih antar batang/bundle kurang dari
  5.10.3.1.2) atau `2D32 tidak cukup` (luas satu lapis pada spasi input tidak cukup).
- Belah ketupat oranye dengan pita latar: `V_n,maks` terlampaui (di contoh: sekitar pilar). Catatan di
  pojok mengingatkan bahwa menambah kaki tidak menolong; penampang harus diperbesar.
- Lingkaran ungu: status tidak OK (silang hitam = luas terpasang di station itu). Titik abu-abu kosong:
  tulangan bagian itu tidak perlu di station tersebut.

![Spaghetti kebutuhan sengkang web per kombinasi](../../../docs/box_girder/img/spaghetti_bagian_sengkang.png)

Pilihan **Spaghetti** pada diagram per bagian:

- Garis tipis: kebutuhan tiap kombinasi (biru; oranye = kombinasi berawalan `E`/gempa).
- Garis merah tegas: tulangan terpasang (envelope), dengan label penulangan di tiap perubahan.
- Garis biru tua: envelope kebutuhan (maksimum semua kombinasi).
- Lingkaran ungu / silang hitam: kebutuhan / terpasang di station dengan status tidak OK.
- Tulangan transversal diplot sebagai A/s (mm²/mm) agar kombinasi dengan spasi berbeda bisa dibandingkan.
- Station tanpa kebutuhan bernilai nol, sehingga garis tidak menyambung melompati celah.

### Gaya terfaktor vs tahanan terfaktor (M, V, T)

Dasar tahanan dipilih: **hasil desain per kombinasi** atau **tulangan envelope terpasang**
(perlu verifikasi terpasang dijalankan dulu). Ada tiga jenis plot:

| Jenis | Isi | Kegunaan |
|---|---|---|
| Kombinasi penentu per station | gaya dan tahanan dari kombinasi dengan rasio terbesar (momen: per tanda) | ringkas, satu titik per station (momen: satu per tanda) |
| Spaghetti | gaya semua kombinasi, tahanan maksimum/minimum antar kombinasi dan kombinasi penentu | melihat sebaran gaya |
| **Rasio gaya/tahanan** | setiap kombinasi dibagi tahanannya sendiri, batas 1,0 | **membaca status tiap kombinasi** |

#### Kombinasi penentu per station

![Torsi: T_u dan phi T_n kombinasi penentu, tulangan terpasang](../../../docs/box_girder/img/penentu_torsi.svg)

- Di tiap station hanya digambar **satu** kombinasi: yang rasio gaya/tahanannya terbesar. Untuk momen,
  kombinasi penentu dicari **terpisah untuk momen positif dan negatif**, karena di dekat titik balik
  satu station bisa memuat keduanya dari kombinasi berbeda. Bila hanya diambil satu, tanda dengan
  rasio lebih kecil hilang dari plot walau gayanya besar (data proyek, station 21,5: M_u+ 134.305 kN·m
  rasio 0,69 tertutup oleh M_u− 55.046 kN·m rasio 0,85).
- Di station 50, kombinasi penentunya E1X: geser besar memakai sebagian besar kaki sengkang sehingga
  φT_n tinggal ±10.500 kN·m (silang hitam), lebih kecil dari T_u = 23.750 kN·m (lingkaran ungu). Di
  station sebelahnya penentunya kombinasi lain dengan φT_n jauh lebih tinggi, sehingga garis merah
  tampak melonjak naik-turun.
- Torsi di bawah garis hijau titik-titik 0,25 φT_cr boleh diabaikan dan tidak ditandai.

#### Spaghetti

![Spaghetti torsi: T_u semua kombinasi, phi T_n maksimum/minimum dan kombinasi penentu](../../../docs/box_girder/img/spaghetti_torsi.png)

- Garis tipis: gaya tiap kombinasi (biru; oranye = gempa).
- Garis merah tegas / putus-putus: tahanan **maksimum / minimum** antar kombinasi di station itu.
- Garis hitam: tahanan **kombinasi penentu** (rasio terbesar), bukan tahanan untuk semua kombinasi.
- Lingkaran ungu: setiap run yang gayanya melebihi **tahanannya sendiri**; silang hitam: tahanan
  kombinasi itu.
- Garis tipis di atas garis hitam **belum tentu gagal**. Di contoh, station 50:

  | Kombinasi | V_u (kN) | T_u (kN·m) | φT_n (kN·m) | Status |
  |---|---|---|---|---|
  | E1Y | 17.938 | 37.600 | 37.838 (garis merah tegas) | OK, walau jauh di atas garis hitam |
  | E1X | 28.938 | 23.750 | 10.480 (garis hitam) | tidak OK (lingkaran ungu) |

  Geser E1Y lebih kecil sehingga sisa kaki sengkangnya lebih banyak; yang gagal justru E1X dengan
  T_u yang lebih kecil.
- Momen digambar terpisah untuk momen positif dan negatif, dengan sumbu dibalik: momen negatif
  (tumpuan) di atas, momen positif (lapangan) di bawah.

![Spaghetti momen: M_u semua kombinasi, sumbu momen dibalik](../../../docs/box_girder/img/spaghetti_momen.png)

Mengapa status dibaca dari garis hitam dan penanda, bukan dari garis merah maksimum atau minimum
(model sintetis, torsi, tulangan terpasang):

| Dibandingkan dengan | Dampak |
|---|---|
| Maksimum | 2 dari 2 run yang gagal tampak aman, karena maksimum milik kombinasi dengan geser lebih kecil |
| Minimum | 50 run yang OK tampak gagal (alarm palsu) |
| Kombinasi penentu | Menampilkan pasangan gaya-tahanan dengan rasio terbesar |

#### Rasio gaya/tahanan

![Rasio T_u / phi T_n tiap kombinasi, tulangan terpasang](../../../docs/box_girder/img/rasio_torsi.png)

![Rasio V_u / phi V_n tiap kombinasi, desain per kombinasi](../../../docs/box_girder/img/rasio_geser.png)

- Setiap kombinasi dibagi tahanannya sendiri: di atas garis merah 1,0 tidak OK, di bawahnya aman
  terhadap gaya tersebut. Inilah cara yang disarankan untuk membaca status.
- Garis biru tua: rasio maksimum per station. Lingkaran ungu: rasio > 1. Lingkaran kosong: di atas
  batas sumbu (maksimal 3), termasuk tahanan = 0.
- Torsi yang boleh diabaikan (T_u ≤ 0,25 φT_cr) diberi rasio 0, sehingga di contoh garis torsi
  turun ke nol di sebagian besar bentang.
- Contoh torsi (terpasang): hanya E1X di station 50 yang melewati 1,0 (rasio 2,27); E1Y di station
  yang sama 0,99.
- Contoh geser (desain per kombinasi): di sekitar pilar V_u melebihi `V_n,maks`, sehingga desain
  tidak bisa memenuhi dengan menambah sengkang. Rasio E1X 1,42–1,72 di station 47,5–52,5 dan E1Y 1,06
  di station 50; kombinasi lain didesain sampai rasio ≤ 1.
- Rasio hanya membandingkan gaya dengan tahanan. Pemeriksaan lain (5.7.3.5, tulangan minimum,
  tata letak) dibaca dari status run atau Excel.

## Output

| Output | Isi |
|---|---|
| Excel ringkasan | sheet Envelope, Envelope rinci, Ringkasan, Detail, Run, Run terpasang (bila ada), Gaya penentu (dan Gaya penentu terpasang), Pengaturan, Catatan |
| Excel output lengkap | semua input dan hasil antara, satu baris per section × kombinasi (lihat di bawah) |
| PDF ringkasan | pengaturan, ringkasan per bagian, diagram dan spaghetti per bagian, gaya vs tahanan, rasio, spaghetti gaya, envelope per section, daftar run tidak OK, catatan |
| PDF lembar gambar | satu halaman A4 landscape per plot batch, dengan kop gambar teknik (lihat di bawah) |
| ZIP PDF rinci | laporan format satu penampang untuk section kritis (penentu tiap bagian) dan sampel pilihan, dengan `daftar_isi.csv` (section, kombinasi, alasan) |

### Lembar gambar

![Contoh lembar gambar: sengkang web](../../../docs/box_girder/img/lembar_sengkang.png)

Tombol *PDF lembar gambar* menyusun semua plot batch menjadi lembar gambar A4 landscape, satu
plot per halaman. Urutannya: diagram per bagian tulangan, spaghetti per bagian, gaya vs tahanan
(M, V, T), rasio, lalu spaghetti gaya. Setiap lembar berisi:

- plot di kiri, dengan catatan umum di bawahnya (satuan, AASHTO LRFD 2020, dasar tahanan, versi);
- **Daftar tidak OK**: station, section, kombinasi, dan penyebabnya (mis. `spasi < minimum`,
  `V_n,maks terlampaui`, `V_u > φV_n (1.85)`), maksimum 14 baris lalu "+n baris lagi";
- **Pengaturan** batch dan **Catatan** (legenda plot dan pasal AASHTO);
- **kop gambar** di kanan bawah: proyek, klien, judul gambar, revisi, status merah opsional
  (bawaan kosong, mis. "UNTUK DIPERIKSA"), nomor gambar `<prefiks>-01`, lembar n/N, skala
  (tanpa skala), tanggal, dibuat/diperiksa/disetujui, dan logo bila ada.

Isian kop ada di expander *Kop lembar gambar dan laporan* di bagian unduh. Isian yang sama juga dipakai
untuk header PDF ringkasan dan laporan rinci. Isian ini tidak ikut disimpan ke file `.json`.

Setiap file dibuat saat tombolnya diklik (*Excel ringkasan*, *PDF ringkasan*, *PDF lembar gambar*,
*Excel output lengkap*), lalu langsung disimpan; untuk ribuan run satu file bisa memakan 10–40 detik.
Plot dibuat saat pilihannya dibuka dan disimpan sementara, jadi berpindah pilihan plot tidak
menggambar ulang yang sudah ada.

**Memilih sampel laporan rinci.** Di atas pilihan sampel ada tabel **gaya penentu per section**
(mengikuti dasar tahanan yang dipilih). Untuk tiap section tabel berisi kombinasi pemberi M_u+ maks,
M_u− maks, V_u maks, T_u maks, rasio gaya/tahanan sendiri terbesar untuk M, V, T (999 = tahanan 0),
kombinasi penentu envelope, dan jumlah perhitungan tidak OK. Tabel bisa difilter (semua / ada yang
tidak OK / section kritis), diurutkan per kolom, dan diunduh sebagai CSV.

- Centang baris tabel untuk menjadikannya sampel; section lain bisa ditambah lewat pencarian manual.
- Pilih kriteria laporan (bawaan semua kriteria). Satu PDF dibuat per kombinasi; kriteria yang
  jatuh pada kombinasi sama digabung, misalnya "M_u− maks, V_u maks".
- Kombinasi lain bisa ditambahkan per section di bagian *Kombinasi tambahan*.
- Daftar PDF yang akan dibuat beserta alasannya ditampilkan sebelum tombol ZIP.

**Excel output lengkap** dibuat lewat tombol *Excel output lengkap*. Sheet **Keterangan** di
awal berisi daftar sheet, konvensi tanda, dan pengaturan batch. Setiap baris diawali kolom kunci
Station, Elem, Part, Kombinasi, M_u (bertanda), V_u, T_u, N_u, dan status run.

| Sheet | Isi |
|---|---|
| Kapasitas | gaya terfaktor vs tahanan terfaktor seluruh box, status run |
| Input | input tiap run (material, geometri, gaya, mode tulangan) |
| Penampang | parameter material dan properti penampang |
| Lentur | metode pendekatan dan tulangan minimum |
| Kompatibilitas regangan | bila dihitung |
| Geser | prosedur umum (per web) atau segmental (box) |
| Torsi | 5.7.2.1, 5.7.3.6, 5.12.5.3.8d |
| Longitudinal 5.7.3.5 | tulangan longitudinal akibat geser |
| Distribusi tulangan | pembagian A_l torsi dan A_s ke pelat/web |
| Desain A_s | kebutuhan dan pemilihan A_s |
| Sengkang & A_t | pemilihan sengkang web dan A_t pelat |
| Cek | satu baris per run × pemeriksaan (pasal, kebutuhan, kapasitas, rasio) |
| Resume tulangan | satu baris per run × bagian |
| Tendon | per section, tidak bergantung kombinasi |

Bila verifikasi terpasang sudah dijalankan, sheet yang sama ditambahkan dengan awalan
**Terpasang -** (kecuali Tendon). Untuk sekitar 7.600 run (±170 section × ±45 kombinasi) file ini
sekitar 35 MB dan butuh ±40 detik.

## Keterbatasan

**Geometri dan material**

- Box **satu sel** (dua web), tinggi konstan sepanjang section, web vertikal atau miring simetris.
- Hanya **tendon terlekat** (bonded).
- f_y ≤ 420 MPa.
- Kompatibilitas regangan memakai kurva strand PCI, hanya untuk f_pu = 1860 MPa.

**Gaya dan faktor**

- **φ kekuatan dipakai untuk semua kombinasi**, termasuk kombinasi gempa. φ = 1,0 untuk extreme
  event (1.3.2.1) belum diterapkan, sehingga hasil kombinasi gempa konservatif.
- V_p = 0 pada batch; gaya lateral (Shear-y, Moment-z) diabaikan.
- Gaya respons spektrum dipakai sebagai gaya bersamaan (konservatif).

**Penulangan**

- Kaki sengkang dalam hanya menahan geser; torsi hanya oleh kaki luar.
- Kaki sengkang per web dibatasi `n_legs_max` (UI: hingga 12).
- Bundle maksimum 2 batang (5.10.3.1.5 mengizinkan hingga 4).
- Diameter yang dipilih D13–D32.
- Tulangan susut dan suhu (5.10.6) tidak dihitung dan tetap harus dipasang.
- Prosedur segmental tidak meninjau 5.7.3.5.
- Selimut (`cover`) hanya untuk sketsa penulangan, tidak memengaruhi kapasitas.

**Batch dan plot**

- Envelope tulangan diambil per bagian secara terpisah; tata letak gabungan dicek pada verifikasi
  terpasang (pemeriksaan tata letak resume tidak termasuk).
- Tahanan di plot berbeda antar kombinasi; baca status dari lingkaran ungu atau plot rasio
  (lihat [Membaca plot](#membaca-plot)).
- Plot rasio tidak mencakup pemeriksaan 5.7.3.5, tulangan minimum, dan tata letak.
- Waktu proses untuk sekitar 7.600 run: batch ±25–30 detik, verifikasi terpasang ±8 detik,
  Excel output lengkap ±40 detik.

## Issue terbuka

| No. | Topik |
|---|---|
| #1 | Tendon tak terlekat (5.6.3.1.2) dan kombinasi terlekat/tak terlekat (5.6.3.1.3) |
| #2 | Box multi-sel (lebih dari dua web) |
| #3 | φ = 1,0 untuk kombinasi gempa (extreme event, 1.3.2.1) |

## Verifikasi dan tes

- Rumus diverifikasi terhadap panduan `references/reference_for_box_girder/main.typ` (Contoh A, B, C)
  dan nomor persamaan dicek ke AASHTO LRFD 2020.
- Tes: `tests/test_box_girder.py` (satu penampang) dan `tests/test_box_girder_batch.py` (batch,
  plot, Excel).

```powershell
uv run pytest -q tests/test_box_girder.py tests/test_box_girder_batch.py
```

## File modul

| File | Isi |
|---|---|
| `core.py` | model input/output Pydantic dan seluruh perhitungan |
| `defaults.py` | nilai bawaan UI |
| `figures.py` | gambar SVG dinamis (penampang, lentur, geser, torsi, penulangan) |
| `context.py` | penyusun konteks laporan Jinja2 |
| `report.typ` | template laporan satu penampang |
| `ui.py` | aplikasi NiceGUI: kerangka, halaman satu penampang |
| `ui_logic.py` | state input `in_*`, penyusun `BoxGirderInput`, header laporan (tanpa tampilan) |
| `batch.py` | pembaca CSV, run per section × kombinasi, envelope, verifikasi terpasang |
| `batch_figures.py` | plot SVG per bagian dan gaya vs tahanan |
| `batch_spaghetti.py` | plot matplotlib: spaghetti dan rasio |
| `batch_full.py` | Excel output lengkap |
| `batch_output.py` | Excel ringkasan, PDF ringkasan, ZIP PDF rinci |
| `batch_report.typ` | template PDF ringkasan batch |
| `batch_ui.py` | halaman batch NiceGUI |
