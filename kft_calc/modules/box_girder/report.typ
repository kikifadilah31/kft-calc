{#- Format angka: f(x, d) -> x dengan d desimal -#}
{%- macro f(x, d=1) -%}{{ ("%." ~ d ~ "f") | format(x) }}{%- endmacro -%}
{%- macro okn(cond) -%}{% if cond %}#margin-note(ok){% else %}#margin-note(not-ok){% endif %}{%- endmacro -%}
{%- set pos = i.moment_sign == "positive" -%}
{%- set fl = r.flexure -%}
{%- set sec = r.section -%}
{%- set mat = r.material -%}
{%- set mr = r.min_reinf -%}
{%- set sc = r.strain_compat -%}
{%- set tor = r.torsion -%}
{%- set sg = r.shear_general -%}
{%- set ss = r.shear_segmental -%}
#import "template.typ": *

#show: calc-sheet.with(
  client: "{{ client }}",
  project: "{{ project }}",
  project-number: "{{ project_number }}",
  job: "{{ job }}",
  date: "{{ date }}",
  version: "{{ version }}",
  engineer: "{{ engineer }}",
  checked-by: "{{ checked_by }}",
  reviewer: "{{ reviewer }}",
  logo: {{ logo_typ }},
  // Khusus laporan box girder: lebih padat dari bawaan template (12 pt, 1.3 em)
  font-size: 10pt,
  line-spacing: 0.9em,
  v-spacing: 0.9em,
)

// ==========================================
// CALCULATION SHEET — Kapasitas Penampang Box Girder
// Versi: 1.0
// Referensi: AASHTO LRFD 2020 (9th Ed.)
// ==========================================

#set table(stroke: 0.5pt + luma(150), inset: 4pt)

// Tinggi baris mengikuti isi sebenarnya agar pecahan tidak bertabrakan
#set text(top-edge: "bounds", bottom-edge: "bounds")

// Persamaan inline ditampilkan dalam display style (pecahan ukuran penuh)
#show math.equation.where(block: false): it => {
  if it.has("label") and it.label == <disp> { it } else {
    [#math.equation(block: false, math.display(it.body)) <disp>]
  }
}

= Kapasitas Penampang Box Girder — {{ element_id | replace("_", "\_") | replace("*", "\*") }}

Pemeriksaan kondisi batas kekuatan (_Strength Limit State_) penampang box girder beton prategang pasca-tarik satu sel (_single-cell_) dengan _bonded tendon_. Penampang ditinjau pada *momen {{ "positif (flens atas tertekan)" if pos else "negatif (pelat bawah tertekan)" }}*, konstruksi *{{ {"non_segmental": "non-segmental", "segmental_cip": "segmental cor di tempat", "segmental_precast": "segmental pracetak"}[i.segment_type] }}*, prosedur geser/torsi *{{ "Pasal 5.7.3 (Prosedur Umum)" if i.shear_procedure == "general" else "Pasal 5.12.5.3.8 (segmental)" }}*.

#figure(image(bytes("{{ figs.section }}"), format: "svg", width: 100%), caption: [Penampang idealisasi yang dihitung (berskala) dengan dimensi input, tendon, tulangan non-prategang, dan duct.])

== Data Input
{%- if station or elem or part %}

*Lokasi penampang*\
{%- if station %}
#tab Station = {{ station }} \
{%- endif %}
{%- if elem %}
#tab Elemen = {{ elem }} \
{%- endif %}
{%- if part %}
#tab Part = {{ part }}
{%- endif %}
{%- endif %}

*Material*\
#tab Kuat tekan beton, $f'_c$ = {{ f(i.fc, 1) }} #u("MPa") \
#tab Faktor beton ringan, $lambda$ = {{ f(i.lam, 2) }} \
#tab Berat isi beton, $w_c$ = {{ f(i.wc, 0) }} #u("kg/m³") \
#tab Kuat tarik strand, $f_"pu"$ = {{ f(i.fpu, 0) }} #u("MPa") \
#tab Kuat leleh strand, $f_"py"$ = {{ f(i.fpy_ratio, 2) }} $f_"pu"$ = {{ f(mat.fpy, 1) }} #u("MPa") \
#tab Tegangan efektif strand setelah seluruh kehilangan prategang, $f_"pe"$ = {{ f(i.fpe, 1) }} #u("MPa"){% if sec.fpe_per_tendon %} (global, hanya untuk tendon tanpa $f_"pe"$ sendiri; lihat tabel tendon){% endif %} \
#tab Modulus elastis strand, $E_p$ = {{ f(i.Ep, 0) }} #u("MPa") \
#tab Kuat leleh tulangan dan sengkang, $f_y$ = {{ f(i.fy, 0) }} #u("MPa") \
#tab Modulus elastis tulangan, $E_s$ = {{ f(i.Es, 0) }} #u("MPa")

*Geometri*\
#tab Tinggi box, $h$ = {{ f(i.h, 0) }} #u("mm") \
#tab Lebar efektif pelat atas, $b_"atas"$ = {{ f(i.b_top, 0) }} #u("mm") \
#tab Tebal pelat atas, $t_"atas"$ = {{ f(i.t_top, 0) }} #u("mm") \
#tab Jumlah web, $n$ = {{ i.n_webs }} \
#tab Tebal satu web, $t_"web"$ = {{ f(i.t_web, 0) }} #u("mm") \
#tab Lebar pelat bawah, $b_"bawah"$ = {{ f(i.b_bot, 0) }} #u("mm") \
#tab Panjang kantilever tiap sisi, $b_"kant"$ = {{ f(sec.b_cant, 0) }} #u("mm"){% if i.b_cant is none %} (web vertikal){% endif %} \
#tab Tebal pelat bawah, $t_"bawah"$ = {{ f(i.t_bot, 0) }} #u("mm") \
#tab Diameter duct di web, $phi_"duct"$ = {{ f(i.d_duct, 0) }} #u("mm") \
#tab Kondisi duct: {{ "_grouted_" if i.duct_grouted else "_ungrouted_" }}

*Tendon dan tulangan sisi tarik*\
{% if sec.A_ps <= 0 -%}
#tab Penampang tanpa tendon aktif: dihitung sebagai *beton bertulang* ($A_"ps"$ = 0, $P_e$ = 0). \
{% elif sec.multi_tendon -%}
#tab Tendon multi-layer: {{ sec.tendon_rows | length }} tendon, jarak $y_p$ diukur dari serat atas; $d_p$ dari serat tekan terluar ({{ "serat bawah, momen negatif: " if not pos else "serat atas, momen positif: " }}$d_p = {{ "h - y_p" if not pos else "y_p" }}$). \
{% if figs.tendon_origin %}
#figure(image(bytes("{{ figs.tendon_origin }}"), format: "svg", width: 100%), caption: [Asal pengukuran posisi tendon: $y_p$ dari serat atas (positif ke bawah), $x_p$ dari centerline box (kiri negatif, hanya untuk gambar).])
{% endif -%}
{% else -%}
#tab Jumlah strand, $n_"strand"$ = {{ i.n_strands }} \
#tab Luas satu strand, $A_"strand"$ = {{ f(i.A_strand, 1) }} #u("mm²") \
#tab Titik berat tendon dari serat tarik, $y_"ps"$ = {{ f(i.y_ps, 0) }} #u("mm") \
{% endif -%}
#tab Luas tulangan non-prategang sisi tarik, $A_s$ = {{ f(i.A_s, 0) }} #u("mm²"){% if r.as_design is not none %} (hasil iterasi mode desain){% endif %} \
#tab Jarak serat tekan ke titik berat $A_s$, $d_s$ = {{ f(i.d_s, 0) }} #u("mm") \
#tab Jumlah kaki sengkang per web (kaki dalam hanya menahan geser; torsi pada kaki luar), $n_"kaki"$ = {{ i.n_legs }} \
#tab Diameter nominal tulangan sengkang web, $d_b$ = {{ f(i.d_stirrup, 0) }} #u("mm") \
#tab Spasi sengkang, $s$ = {{ f(i.s, 0) }} #u("mm") \
#tab Spasi tulangan longitudinal pelat (tulangan utama lentur), $s_"pelat"$ = {{ f(i.s_slab_bar, 0) }} #u("mm") \
#tab Spasi tulangan longitudinal web ($A_ell$), $s_"web"$ = {{ f(i.s_web_bar, 0) }} #u("mm") \
#tab Selimut beton ke sengkang (untuk sketsa penulangan), $c_c$ = {{ f(i.cover, 0) }} #u("mm") \
#tab Mode penulangan: {{ {"check": "cek (input D dan s)", "spacing": "input spasi → diameter", "diameter": "input diameter → spasi (bulat ke bawah 50 mm)"}[i.bar_mode] }} \
#tab Penentuan $A_s$: {{ "mode desain (iterasi)" if r.as_design is not none else "input user" }}

*Gaya dalam terfaktor bersamaan (seluruh box)*\
#tab Momen terfaktor, $|M_u|$ = {{ f(i.M_u, 1) }} #u("kN·m") \
#tab Geser terfaktor, $V_u$ = {{ f(i.V_u, 1) }} #u("kN") \
#tab Komponen vertikal prategang, $V_p$ = {{ f(i.V_p, 1) }} #u("kN") \
#tab Torsi terfaktor, $T_u$ = {{ f(i.T_u, 1) }} #u("kN·m") \
#tab Gaya aksial terfaktor (tarik positif), $N_u$ = {{ f(i.N_u, 1) }} #u("kN")

*Faktor tahanan (5.5.4.2)*\
#tab Batas atas faktor tahanan lentur, $phi_"max"$ = {{ f(i.phi_flexure_max, 2) }} \
#tab Faktor tahanan geser dan torsi, $phi_v$ = {{ f(i.phi_v, 2) }} \
#tab Faktor tahanan aksial, $phi_c$ = {{ f(i.phi_c, 2) }}

{% if sec.A_g_is_override or sec.I_g_is_override or sec.y_t_is_override or sec.S_is_override or mr.fcpe_is_override or tor.A_o_is_override or tor.p_h_is_override or tor.A_cp_is_override or tor.p_c_is_override or tor.b_e_is_override or r.rebar.Al_ratios_manual or r.rebar.As_ratio_manual -%}
*Input manual (opsional)*\
{% if sec.A_g_is_override %}#tab Luas penampang bruto, $A_g$ = {{ f(sec.A_g, 0) }} #u("mm²") (geometri: {{ f(sec.A_g_geo, 0) }}) \
{% endif %}{% if sec.I_g_is_override %}#tab Momen inersia bruto, $I_g$ = {{ f(sec.I_g / 1e12, 4) }} $times 10^12$ #u("mm⁴") (geometri: {{ f(sec.I_g_geo / 1e12, 4) }} $times 10^12$) \
{% endif %}{% if sec.y_t_is_override %}#tab Sumbu berat ke serat atas, $y_t$ = {{ f(sec.y_t, 1) }} #u("mm") (geometri: {{ f(sec.y_t_geo, 1) }}) \
{% endif %}{% if sec.S_is_override %}#tab Modulus penampang serat atas dari model, $S_"c,atas" = {{ f(sec.S_top / 1e9, 4) }} times 10^9$ #u("mm³") \
{% if sec.S_bot and not sec.I_g_is_override %}#tab Modulus penampang serat bawah dari model, $S_"c,bawah" = {{ f(sec.S_bot / 1e9, 4) }} times 10^9$ #u("mm³") \
{% endif %}#tab ({% if sec.I_g_is_override %}bersama $I_g$ manual menentukan $y_t${% else %}menentukan $y_t$ dan $I_g${% endif %}; geometri: $y_t$ = {{ f(sec.y_t_geo, 1) }} mm) \
{% endif %}{% if mr.fcpe_is_override %}#tab Tegangan tekan prategang efektif di serat tarik (dari model), $f_"cpe"$ = {{ f(mr.fcpe, 3) }} #u("MPa") (hitungan: {{ f(mr.fcpe_geo, 3) }}) \
{% endif %}{% if tor.A_o_is_override %}#tab Luas yang dilingkupi lintasan aliran geser, $A_o$ = {{ f(tor.A_o / 1e6, 4) }} $times 10^6$ #u("mm²") (geometri: {{ f(tor.A_o_geo / 1e6, 4) }} $times 10^6$) \
{% endif %}{% if tor.p_h_is_override %}#tab Keliling garis sumbu sengkang tertutup, $p_h$ = {{ f(tor.p_h, 0) }} #u("mm") (geometri: {{ f(tor.p_h_geo, 0) }}) \
{% endif %}{% if tor.A_cp_is_override %}#tab Luas keliling luar beton, $A_"cp"$ = {{ f(tor.A_cp / 1e6, 4) }} $times 10^6$ #u("mm²") (geometri: {{ f(tor.A_cp_geo / 1e6, 4) }} $times 10^6$) \
{% endif %}{% if tor.p_c_is_override %}#tab Keliling luar beton, $p_c$ = {{ f(tor.p_c, 0) }} #u("mm") (geometri: {{ f(tor.p_c_geo, 0) }}) \
{% endif %}{% if tor.b_e_is_override %}#tab Tebal dinding efektif, $b_e$ = {{ f(tor.b_e, 0) }} #u("mm") (geometri: {{ f(tor.b_e_geo, 0) }}) \
{% endif %}{% if r.rebar.Al_ratios_manual %}#tab Proporsi $A_ell$ pelat atas, $r_"atas"$ = {{ f(r.rebar.ratio_top, 3) }} \
#tab Proporsi $A_ell$ pelat bawah, $r_"bawah"$ = {{ f(r.rebar.ratio_bot, 3) }} \
#tab Proporsi $A_ell$ web kiri, $r_"web kiri"$ = {{ f(r.rebar.ratio_web_left, 3) }} \
#tab Proporsi $A_ell$ web kanan, $r_"web kanan"$ = {{ f(r.rebar.ratio_web_right, 3) }} \
{% endif %}{% if r.rebar.As_ratio_manual %}#tab Porsi $A_s$ pelat atas di kantilever, $r_"kant"$ = {{ f(r.rebar.ratio_cantilever, 3) }} \
{% endif %}
{%- endif %}

== Parameter Material dan Properti Penampang

Faktor blok tegangan persegi ekuivalen, $alpha_1$:\
{% if i.fc <= 69 -%}
#custom-eq("[AASHTO 2020, 5.6.2.2]", $alpha_1 = 0.85 quad "untuk" f'_c <= 69 "MPa"$) \
#tab $alpha_1 = {{ f(mat.alpha1, 3) }}$
{%- else -%}
#custom-eq("[AASHTO 2020, 5.6.2.2]", $alpha_1 = 0.85 - 0.02 (f'_c - 69)/6.9 >= 0.75$) \
#tab $alpha_1 = 0.85 - 0.02 ({{ f(i.fc, 1) }} - 69)/6.9 = {{ f(mat.alpha1, 3) }}$
{%- endif %}

Rasio tinggi blok tegangan persegi ekuivalen terhadap tinggi garis netral, $beta_1$:\
{% if i.fc <= 28 -%}
#custom-eq("[AASHTO 2020, 5.6.2.2]", $beta_1 = 0.85 quad "untuk" f'_c <= 28 "MPa"$) \
#tab $beta_1 = {{ f(mat.beta1, 3) }}$
{%- else -%}
#custom-eq("[AASHTO 2020, 5.6.2.2]", $beta_1 = 0.85 - 0.05 (f'_c - 28)/7 >= 0.65$) \
#tab $beta_1 = 0.85 - 0.05 ({{ f(i.fc, 1) }} - 28)/7 = {{ f(mat.beta1, 3) }}$
{%- endif %}

Konstanta jenis baja prategang, $k$:\
#custom-eq("[AASHTO 2020, Eq. 5.6.3.1.1-2]", $k = 2 (1.04 - f_"py"/f_"pu")$) \
#tab $k = 2 (1.04 - {{ f(i.fpy_ratio, 2) }}) = {{ f(mat.k, 3) }}$

Modulus runtuh beton, $f_r$:\
#custom-eq("[AASHTO 2020, 5.4.2.6]", $f_r = 0.63 lambda sqrt(f'_c)$) \
#tab $f_r = 0.63 dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}) = {{ f(mat.fr, 3) }}$ #u("MPa")

Modulus elastisitas beton, $E_c$:\
#custom-eq("[AASHTO 2020, Eq. 5.4.2.4-1]", $E_c = 0.0017 K_1 w_c^2 f'_c^(0.33)$) \
#tab $E_c = 0.0017 dot {{ f(i.K1, 2) }} dot {{ f(i.wc, 0) }}^2 dot {{ f(i.fc, 1) }}^(0.33) = {{ f(mat.Ec, 0) }}$ #u("MPa")

Lebar luar sel di serat atas, $b_"sel,atas"$:\
#tab $b_"sel,atas" = b_"atas" - 2 b_"kant"$ \
#tab $b_"sel,atas" = {{ f(i.b_top, 0) }} - 2 dot {{ f(sec.b_cant, 0) }} = {{ f(sec.b_cell_top, 0) }}$ #u("mm")

Kemiringan web terhadap vertikal, $psi$:\
#tab $psi = arctan(((b_"sel,atas" - b_"bawah")\/2)\/h)$ \
#tab $psi = arctan((({{ f(sec.b_cell_top, 0) }} - {{ f(i.b_bot, 0) }})\/2)\/{{ f(i.h, 0) }}) = {{ f(sec.psi_deg, 3) }}°$

Lebar horizontal satu web, $t_"web,h"$ ($t_"web"$ = tebal tegak lurus web):\
#tab $t_"web,h" = t_"web"\/cos psi$ \
#tab $t_"web,h" = {{ f(i.t_web, 0) }}\/cos({{ f(sec.psi_deg, 3) }}°) = {{ f(sec.t_web_h, 1) }}$ #u("mm")

Luas penampang bruto, $A_g$:\
{% if sec.A_g_is_override -%}
#tab $A_g = {{ f(sec.A_g, 0) }}$ #u("mm²") (input manual)
{%- elif sec.psi_deg != 0 -%}
#tab $A_g = A_"luar" - A_"rongga"$ (poligon luar dikurangi rongga sel) \
#tab $A_g = {{ f(sec.A_outer, 0) }} - {{ f(sec.A_void, 0) }} = {{ f(sec.A_g, 0) }}$ #u("mm²")
{%- else -%}
#tab $A_g = b_"atas" t_"atas" + n t_"web" (h - t_"atas") + (b_"bawah" - n t_"web") t_"bawah"$ \
#tab $A_g = {{ f(i.b_top, 0) }} dot {{ f(i.t_top, 0) }} + {{ i.n_webs }} dot {{ f(i.t_web, 0) }} ({{ f(i.h, 0) }} - {{ f(i.t_top, 0) }}) + ({{ f(i.b_bot, 0) }} - {{ i.n_webs }} dot {{ f(i.t_web, 0) }}) {{ f(i.t_bot, 0) }} = {{ f(sec.A_g, 0) }}$ #u("mm²")
{%- endif %}

Jarak sumbu berat ke serat atas, $y_t$:\
{% if sec.S_is_override and sec.I_g_is_override -%}
#tab Dari momen inersia dan modulus penampang serat atas model ($S_"c,bawah"$ tidak dipakai): \
#tab $y_t = I_g\/S_"c,atas"$ \
#tab $y_t = {{ f(sec.I_g / 1e12, 4) }} times 10^12 \/ ({{ f(sec.S_top / 1e9, 4) }} times 10^9) = {{ f(sec.y_t, 1) }}$ #u("mm")
{%- elif sec.S_is_override -%}
#tab Dari modulus penampang model, $S_"c,atas" = {{ f(sec.S_top / 1e9, 4) }} times 10^9$ #u("mm³") dan $S_"c,bawah" = {{ f(sec.S_bot / 1e9, 4) }} times 10^9$ #u("mm³"): \
#tab $y_t = h S_"c,bawah"\/(S_"c,atas" + S_"c,bawah")$ \
#tab $y_t = {{ f(i.h, 1) }} dot {{ f(sec.S_bot / 1e9, 4) }} times 10^9\/({{ f(sec.S_top / 1e9, 4) }} times 10^9 + {{ f(sec.S_bot / 1e9, 4) }} times 10^9) = {{ f(sec.y_t, 1) }}$ #u("mm")
{%- elif sec.y_t_is_override -%}
#tab $y_t = {{ f(sec.y_t, 1) }}$ #u("mm") (input manual)
{%- else -%}
#tab $y_t = (sum A_i y_i)/A_g$ ({% if sec.psi_deg != 0 %}poligon luar dikurangi rongga sel{% else %}idealisasi susunan elemen persegi panjang: pelat atas, web, pelat bawah{% endif %}) \
#tab $y_t = {{ f(sec.y_t, 1) }}$ #u("mm")
{%- endif %}

Jarak sumbu berat ke serat bawah, $y_b$:\
#tab $y_b = h - y_t$ \
#tab $y_b = {{ f(i.h, 0) }} - {{ f(sec.y_t, 1) }} = {{ f(sec.y_b, 1) }}$ #u("mm")

Momen inersia penampang bruto, $I_g$:\
{% if sec.S_is_override and not sec.I_g_is_override -%}
#tab $I_g = S_"c,atas" y_t$ \
#tab $I_g = {{ f(sec.S_top / 1e9, 4) }} times 10^9 dot {{ f(sec.y_t, 1) }} = {{ f(sec.I_g / 1e12, 4) }} times 10^12$ #u("mm⁴")
{%- elif sec.I_g_is_override -%}
#tab $I_g = {{ f(sec.I_g / 1e12, 4) }} times 10^12$ #u("mm⁴") (input manual)
{%- else -%}
{% if sec.psi_deg != 0 -%}
#tab $I_g = I_"luar" - I_"rongga"$ terhadap sumbu berat (integrasi poligon, rumus _shoelace_) {% else -%}
#tab $I_g = sum (b_i h_i^3\/12 + A_i (y_i - y_t)^2)$ {% endif -%}
\
#tab $I_g = {{ f(sec.I_g / 1e12, 4) }} times 10^12$ #u("mm⁴")
{%- endif %}

== Tahanan Lentur

#figure(image(bytes("{{ figs.flexure }}"), format: "svg", width: 100%), caption: [Lentur: daerah tekan dan garis netral, diagram regangan, blok tegangan persegi ekuivalen (Whitney), serta gaya dalam (tinggi berskala, lebar skematis).])

{% if r.as_design is not none -%}
{%- set dz = r.as_design -%}
=== Kebutuhan tulangan lentur (mode desain)
$A_s$ dicari dengan metode biseksi (_bisection_) sampai seluruh syarat sisi tarik terpenuhi, lalu dibulatkan ke jumlah batang. Syarat:
{%- if dz.check_long %} (1) tahanan lentur, (2) tulangan minimum, dan (3) tulangan longitudinal akibat geser (Pasal 5.7.3.5) — $T_"perlu"$ dan $T_"ada"$ dihitung ulang untuk setiap $A_s$ karena $phi_f$, $d_v$, dan $theta$ ikut berubah.
{%- else %} (1) tahanan lentur dan (2) tulangan minimum. Pasal 5.7.3.5 tidak ditinjau pada prosedur geser segmental.
{%- endif %}

Tahanan lentur terfaktor perlu, $M_"r,perlu"$:\
#tab $M_"r,perlu" = max(M_u, min(1.33 M_u, M_"cr"))$ \
#tab $M_"r,perlu" = max({{ f(i.M_u, 1) }}, min(1.33 dot {{ f(i.M_u, 1) }}, {{ f(mr.M_cr, 1) }})) = {{ f(dz.target, 1) }}$ #u("kN·m")
{%- if dz.check_long %}

Syarat tulangan longitudinal akibat geser:\
#tab $T_"ada" = A_"ps" f_"ps" + A_s f_y >= T_"perlu"$ #custom-eq("[AASHTO 2020, Eq. 5.7.3.5-1]", $T_"perlu" = (|M_u|)/(d_v phi_f) + 0.5 N_u/phi_c + (|V_u/phi - V_p| - 0.5 V_s) cot theta$)
{%- endif %}

Tahanan lentur terfaktor tanpa $A_s$, $M_(r,0)$:\
#tab $M_(r,0) = {{ f(dz.M_r0, 1) }}$ #u("kN·m") {{ "≥" if dz.M_r0 >= dz.target else "<" }} $M_"r,perlu"$

{% if dz.check_long -%}
#text(size: 9pt)[#table(
  columns: (auto, auto, auto, auto, auto, auto),
  align: right,
  table.header[*Langkah*][*$A_s$ (mm²)*][*$M_r$ (kN·m)*][*$T_"perlu"$ (kN)*][*$T_"ada"$ (kN)*][*Semua syarat*],
{%- for st in dz.steps %}
  [{{ st.no }}], [{{ f(st.A_s, 0) }}], [{{ f(st.M_r, 1) }}], [{{ f(st.T_dem, 0) }}], [{{ f(st.T_cap, 0) }}], [{{ "ya" if st.ok else "tidak" }}],
{%- endfor %}
)]
{%- else -%}
#table(
  columns: (auto, auto, auto, auto),
  align: right,
  table.header[*Langkah*][*$A_s$ (mm²)*][*$M_r$ (kN·m)*][*$M_r >= M_"r,perlu"$*],
{%- for st in dz.steps %}
  [{{ st.no }}], [{{ f(st.A_s, 0) }}], [{{ f(st.M_r, 1) }}], [{{ "ya" if st.ok else "tidak" }}],
{%- endfor %}
)
{%- endif %}

{% if dz.check_long -%}
Luas tulangan non-prategang perlu dari lentur dan tulangan minimum saja, $A_"s,lentur"$:\
#tab $A_"s,lentur" = {{ f(dz.A_s_req_flex, 0) }}$ #u("mm²")

{% endif -%}
Luas tulangan non-prategang perlu, $A_"s,perlu"$:\
#tab $A_"s,perlu" = {{ f(dz.A_s_req, 0) }}$ #u("mm²") {% if dz.governs == "5.7.3.5" %}(menentukan: tulangan longitudinal akibat geser, Pasal 5.7.3.5){% else %}(menentukan: lentur / tulangan minimum){% endif %}

Penulangan terpasang, $A_"s,terpasang"$ (lebar {{ f(dz.width, 0) }} mm, spasi {{ f(dz.spacing, 0) }} mm):\
{% if dz.D -%}
#tab $n = floor({{ f(dz.width, 0) }}\/{{ f(dz.spacing, 0) }}) + 1 = {{ dz.n_bars }}$ batang, diameter terkecil yang memenuhi seluruh syarat: D{{ f(dz.D, 0) }} \
{% if dz.bundle > 1 %}#tab Bundle {{ dz.bundle }} batang (5.10.3.1.5): D32 tunggal tidak cukup. \
#tab $A_"s,terpasang" = n dot {{ dz.bundle }} pi D^2\/4 = {{ dz.n_bars }} dot {{ dz.bundle }} dot pi dot {{ f(dz.D, 0) }}^2\/4 = {{ f(dz.A_s_prov, 0) }}${% else %}#tab $A_"s,terpasang" = n pi D^2\/4 = {{ dz.n_bars }} dot pi dot {{ f(dz.D, 0) }}^2\/4 = {{ f(dz.A_s_prov, 0) }}${% endif %} #u("mm²") {{ okn(dz.ok) }}
{%- else -%}
#tab $A_"s,terpasang" = 0$ {{ okn(dz.ok) }}
{%- endif %} \
#tab _{{ dz.note | replace("A_s", "A#sub[s]") | replace("A_g", "A#sub[g]") }}_ Perhitungan berikut memakai $A_"s,terpasang"$.

{% endif -%}
=== Metode pendekatan (_approximate method_, _bonded tendon_)
Flens tekan (_compression flange_) berada di {{ "pelat atas" if pos else "pelat bawah" }}.

Lebar efektif flens tekan, $b$:\
#tab $b = b_"{{ "atas" if pos else "bawah" }}" = {{ f(sec.b_comp, 0) }}$ #u("mm")

Tebal flens tekan, $h_f$:\
#tab $h_f = t_"{{ "atas" if pos else "bawah" }}" = {{ f(sec.hf, 0) }}$ #u("mm")

Jumlah lebar horizontal web, $b_w$:\
#tab $b_w = n t_"web,h"$ \
#tab $b_w = {{ i.n_webs }} dot {{ f(sec.t_web_h, 1) }} = {{ f(sec.b_w, 0) }}$ #u("mm")

{% if sec.A_ps <= 0 -%}
Penampang tanpa tendon (beton bertulang): $A_"ps"$ = 0, sehingga suku prategang pada persamaan lentur bernilai nol dan $d_p = d_t = d_s$ = {{ f(i.d_s, 0) }} #u("mm").
{%- elif sec.multi_tendon -%}
Data tendon ($y_p$ dari serat atas, $x_p$ dari centerline box dengan kiri negatif, $d_(p,i)$ dari serat tekan terluar):

#text(size: 8.5pt)[#table(
  columns: (auto, 1fr, auto, auto, auto, auto, auto),
  align: (right, left, right, right, right, right, right),
  table.header[*No*][*ID tendon*][*$A_(p s,i)$ (mm²)*][*$y_(p,i)$ (mm)*][*$x_(p,i)$ (mm)*][*$d_(p,i)$ (mm)*][*$f_(p e,i)$ (MPa)*],
{%- for td in sec.tendon_rows %}
  [{{ loop.index }}], [{{ td.id | replace("_", "\_") }}], [{{ f(td.A_ps, 0) }}], [{{ f(td.y_p, 1) }}], [{% if td.x_p is not none %}{{ f(td.x_p, 0) }}{% else %}—{% endif %}], [{{ f(td.d_p, 1) }}], [{{ f(td.f_pe, 1) }}{% if td.f_pe_global %}#super[g]{% endif %}],
{%- endfor %}
)]

Luas baja prategang total, $A_"ps"$:\
#tab $A_"ps" = sum A_(p s,i)$ \
#tab $A_"ps" = {{ f(sec.A_ps, 0) }}$ #u("mm²")

Titik berat tendon dari serat atas, $y_(p,c)$:\
#tab $y_(p,c) = (sum A_(p s,i) y_(p,i))/A_"ps"$ \
#tab $y_(p,c) = {{ f(sec.y_p_c, 1) }}$ #u("mm")

Jarak serat tekan terluar ke titik berat tendon, $d_p$:\
{% if not pos -%}
#tab $d_p = h - y_(p,c)$ (momen negatif, serat tekan di bawah) \
#tab $d_p = {{ f(i.h, 1) }} - {{ f(sec.y_p_c, 1) }} = {{ f(sec.d_p, 1) }}$ #u("mm")
{%- else -%}
#tab $d_p = y_(p,c)$ (momen positif, serat tekan di atas) \
#tab $d_p = {{ f(sec.d_p, 1) }}$ #u("mm")
{%- endif %}
{%- else -%}
Luas baja prategang, $A_"ps"$:\
#tab $A_"ps" = n_"strand" A_"strand"$ \
#tab $A_"ps" = {{ i.n_strands }} dot {{ f(i.A_strand, 1) }} = {{ f(sec.A_ps, 0) }}$ #u("mm²")

Jarak serat tekan terluar ke titik berat tendon, $d_p$:\
#tab $d_p = h - y_"ps"$ \
#tab $d_p = {{ f(i.h, 0) }} - {{ f(i.y_ps, 0) }} = {{ f(sec.d_p, 0) }}$ #u("mm")
{%- endif %}

Luas tulangan non-prategang sisi tarik, $A_s$:\
#tab $A_s = {{ f(fl.As_used, 0) }}$ #u("mm²") (pada $d_s$ = {{ f(i.d_s, 0) }} #u("mm"))

Jarak serat tekan terluar ke garis netral, $c$ (asumsi perilaku penampang persegi):\
#custom-eq("[AASHTO 2020, Eq. 5.6.3.1.1-4]", $c = (A_"ps" f_"pu" + A_s f_y)/(alpha_1 f'_c beta_1 b + k A_"ps" f_"pu" \/ d_p)$) \
#tab $c = ({{ f(sec.A_ps, 0) }} dot {{ f(i.fpu, 0) }} + {{ f(fl.As_used, 0) }} dot {{ f(i.fy, 0) }})/({{ f(mat.alpha1, 3) }} dot {{ f(i.fc, 1) }} dot {{ f(mat.beta1, 3) }} dot {{ f(sec.b_comp, 0) }} + {{ f(mat.k, 3) }} dot {{ f(sec.A_ps, 0) }} dot {{ f(i.fpu, 0) }} \/ {{ f(sec.d_p, 0) }}) = {{ f(fl.c_rect, 1) }}$ #u("mm")

Tinggi blok tegangan persegi ekuivalen, $a$:\
#custom-eq("[AASHTO 2020, 5.6.2.2]", $a = beta_1 c$) \
#tab $a = {{ f(mat.beta1, 3) }} dot {{ f(fl.c_rect, 1) }} = {{ f(fl.a_rect, 1) }}$ #u("mm") \
{% if fl.is_rectangular -%}
#tab $a = {{ f(fl.a_rect, 1) }} <= h_f = {{ f(sec.hf, 0) }}$ → *perilaku penampang persegi* (_rectangular section_).
{%- else -%}
#tab $a = {{ f(fl.a_rect, 1) }} > h_f = {{ f(sec.hf, 0) }}$ → *perilaku penampang T* (_flanged section_), $c$ dihitung ulang.

Jarak serat tekan terluar ke garis netral, $c$ (perilaku penampang T):\
#custom-eq("[AASHTO 2020, Eq. 5.6.3.1.1-3]", $c = (A_"ps" f_"pu" + A_s f_y - alpha_1 f'_c (b - b_w) h_f)/(alpha_1 f'_c beta_1 b_w + k A_"ps" f_"pu" \/ d_p)$) \
#tab $c = ({{ f(sec.A_ps, 0) }} dot {{ f(i.fpu, 0) }} + {{ f(fl.As_used, 0) }} dot {{ f(i.fy, 0) }} - {{ f(mat.alpha1, 3) }} dot {{ f(i.fc, 1) }} ({{ f(sec.b_comp, 0) }} - {{ f(sec.b_w, 0) }}) {{ f(sec.hf, 0) }})/({{ f(mat.alpha1, 3) }} dot {{ f(i.fc, 1) }} dot {{ f(mat.beta1, 3) }} dot {{ f(sec.b_w, 0) }} + {{ f(mat.k, 3) }} dot {{ f(sec.A_ps, 0) }} dot {{ f(i.fpu, 0) }} \/ {{ f(sec.d_p, 0) }}) = {{ f(fl.c, 1) }}$ #u("mm")

Tinggi blok tegangan persegi ekuivalen, $a$ (perilaku penampang T):\
#tab $a = beta_1 c$ \
#tab $a = {{ f(mat.beta1, 3) }} dot {{ f(fl.c, 1) }} = {{ f(fl.a, 1) }}$ #u("mm")
{%- endif %}
{% if fl.c_over_ds is not none %}
Pemeriksaan leleh tulangan non-prategang ($f_s = f_y$), $c\/d_s$ (5.6.3.1.1):\
#tab $c\/d_s <= 0.003\/(0.003 + epsilon_"cl") = 0.6$ \
#tab $c\/d_s = {{ f(fl.c_rect, 1) }}\/{{ f(i.d_s, 0) }} = {{ f(fl.c_over_ds, 3) }}$ {% if fl.fs_yield_valid %}$<= 0.6$ → $f_s = f_y$ dapat dipakai.{% else %}$> 0.6$ → $f_s = f_y$ *tidak sah*; tahanan lentur diambil dari kompatibilitas regangan.{% endif %}
{% endif %}
{% if sec.A_ps > 0 -%}
Tegangan rata-rata baja prategang, $f_"ps"$:\
#custom-eq("[AASHTO 2020, Eq. 5.6.3.1.1-1]", $f_"ps" = f_"pu" (1 - k c/d_p)$) \
#tab $f_"ps" = {{ f(i.fpu, 0) }} (1 - {{ f(mat.k, 3) }} dot {{ f(fl.c, 1) }}/{{ f(sec.d_p, 0) }}) = {{ f(fl.fps, 1) }}$ #u("MPa")
{%- endif %}

Momen nominal, $M_n$:\
#custom-eq("[AASHTO 2020, Eq. 5.6.3.2.2-1]", $M_n = A_"ps" f_"ps" (d_p - a/2) + A_s f_y (d_s - a/2){% if not fl.is_rectangular %} + alpha_1 f'_c (b - b_w) h_f (a/2 - h_f/2){% endif %}$) \
#tab $M_n = [{{ f(sec.A_ps, 0) }} dot {{ f(fl.fps, 1) }} ({{ f(sec.d_p, 0) }} - {{ f(fl.a, 1) }}/2) + {{ f(fl.As_used, 0) }} dot {{ f(i.fy, 0) }} ({{ f(i.d_s, 0) }} - {{ f(fl.a, 1) }}/2){% if not fl.is_rectangular %} + {{ f(mat.alpha1, 3) }} dot {{ f(i.fc, 1) }} ({{ f(sec.b_comp, 0) }} - {{ f(sec.b_w, 0) }}) {{ f(sec.hf, 0) }} ({{ f(fl.a, 1) }}/2 - {{ f(sec.hf, 0) }}/2){% endif %}] times 10^(-6)$ \
#tab $M_n = {{ f(fl.M_n, 1) }}$ #u("kN·m")

Regangan tarik neto pada baja tarik terluar, $epsilon_t$ ($d_t = d_p$):\
#custom-eq("[AASHTO 2020, Eq. C5.6.2.1-1]", $epsilon_t = 0.003 (d_t - c)/c$) \
#tab $epsilon_t = 0.003 ({{ f(sec.d_t, 0) }} - {{ f(fl.c, 1) }})/{{ f(fl.c, 1) }} = {{ f(fl.eps_t, 5) }}$

Faktor tahanan lentur, $phi$:\
{% if sec.A_ps > 0 -%}
#custom-eq("[AASHTO 2020, Eq. 5.5.4.2-1]", $phi = 0.75 + (0.25 (epsilon_t - 0.002))/(0.005 - 0.002), quad 0.75 <= phi <= phi_"max"$) \
#tab $phi = 0.75 + (0.25 ({{ f(fl.eps_t, 5) }} - 0.002))/(0.005 - 0.002), quad phi_"max" = {{ f(i.phi_flexure_max, 2) }} => phi = {{ f(fl.phi, 3) }}$
{%- else -%}
#custom-eq("[AASHTO 2020, Eq. 5.5.4.2-2]", $phi = 0.75 + (0.15 (epsilon_t - 0.002))/(0.005 - 0.002), quad 0.75 <= phi <= 0.90$) \
#tab $phi = 0.75 + (0.15 ({{ f(fl.eps_t, 5) }} - 0.002))/(0.005 - 0.002), quad phi_"max" = min({{ f(i.phi_flexure_max, 2) }}, 0.90) => phi = {{ f(fl.phi, 3) }}$ (tanpa prategang)
{%- endif %}

Tahanan lentur terfaktor, $M_r$:\
#custom-eq("[AASHTO 2020, Eq. 5.6.3.2.1-1]", $M_r = phi M_n$) \
#tab $M_r = {{ f(fl.phi, 3) }} dot {{ f(fl.M_n, 1) }} = {{ f(fl.M_r, 1) }}$ #u("kN·m")

=== Kompatibilitas regangan
{%- if sc is none %}
#tab _{{ r.strain_compat_note }}_
{%- else %}
{% if sec.fpe_per_tendon -%}
Gaya prategang efektif, $P_e$ ($f_"pe"$ per tendon, lihat tabel data tendon):\
#tab $P_e = sum A_(p s,i) f_(p e,i)$ \
#tab $P_e = {{ f(sec.P_e, 1) }}$ #u("kN")

Tegangan efektif rata-rata tendon, $f_"pe,rata"$:\
#tab $f_"pe,rata" = P_e\/A_"ps"$ \
#tab $f_"pe,rata" = {{ f(sec.P_e, 1) }} times 10^3 \/ {{ f(sec.A_ps, 0) }} = {{ f(sec.f_pe_avg, 2) }}$ #u("MPa")

Titik berat gaya prategang dari serat tarik, $y_"ps,P"$:\
#tab $y_"ps,P" = (sum A_(p s,i) f_(p e,i) y_("ps",i))\/P_e$ \
#tab $y_"ps,P" = {{ f(sec.y_ps_P, 1) }}$ #u("mm") (titik berat luas $y_"ps"$ = {{ f(sec.y_ps, 1) }} mm dipakai untuk $d_p$)

Eksentrisitas gaya prategang terhadap sumbu berat, $e$ ($y$ = jarak sumbu berat ke serat tarik):\
#tab $e = y - y_"ps,P"$ \
#tab $e = {{ f(sec.y_tension, 1) }} - {{ f(sec.y_ps_P, 1) }} = {{ f(sec.e, 1) }}$ #u("mm")
{%- else -%}
Gaya prategang efektif, $P_e$:\
#tab $P_e = A_"ps" f_"pe"$ \
#tab $P_e = {{ f(sec.A_ps, 0) }} dot {{ f(i.fpe, 1) }} times 10^(-3) = {{ f(sec.P_e, 1) }}$ #u("kN")

Eksentrisitas tendon terhadap sumbu berat, $e$ ($y$ = jarak sumbu berat ke serat tarik):\
#tab $e = y - y_"ps"$ \
#tab $e = {{ f(sec.y_tension, 1) }} - {{ f(sec.y_ps, 1) }} = {{ f(sec.e, 1) }}$ #u("mm")
{%- if sec.multi_tendon %} ($y_"ps"$ = titik berat tendon dari serat tarik){% endif %}
{%- endif %}

Kuadrat jari-jari girasi, $r^2$:\
#tab $r^2 = I_g\/A_g$ \
#tab $r^2 = {{ f(sec.I_g / 1e12, 4) }} times 10^12 \/ {{ f(sec.A_g, 0) }} = {{ f(sc.r2, 0) }}$ #u("mm²")

Regangan tendon akibat prategang efektif, $epsilon_"pe"$:\
#custom-eq("[Huang & Hu, Eq. 3-151b]", $epsilon_"pe" = f_"pe"/E_p$) \
{% if sec.fpe_per_tendon -%}
#tab $epsilon_"pe,rata" = {{ f(sec.f_pe_avg, 2) }}/{{ f(i.Ep, 0) }} = {{ "%.6f" | format(sc.eps_pe) }}$ \
#tab _Pada kompatibilitas regangan setiap tendon memakai $epsilon_(p e,i) = f_(p e,i)\/E_p$ sendiri; tegangan lapis $f_i = sum A_(p s,i) f_(p s,i)\/A_"lapis"$._
{%- else -%}
#tab $epsilon_"pe" = {{ f(i.fpe, 1) }}/{{ f(i.Ep, 0) }} = {{ "%.6f" | format(sc.eps_pe) }}$
{%- endif %}

Regangan dekompresi, $epsilon_"de"$:\
#custom-eq("[Huang & Hu, Eq. 3-151c]", $epsilon_"de" = P_e/(A_g E_c) (1 + e^2/r^2)$) \
#tab $epsilon_"de" = ({{ f(sec.P_e, 1) }} times 10^3)/({{ f(sec.A_g, 0) }} dot {{ f(mat.Ec, 0) }}) (1 + {{ f(sec.e, 1) }}^2/{{ f(sc.r2, 0) }}) = {{ "%.6f" | format(sc.eps_de) }}$
{%- if sec.multi_tendon %}

Regangan dekompresi pada level tiap lapis tendon $i$ (eksentrisitas $e_i$):\
#custom-eq("[Huang & Hu, Eq. 3-151c]", $epsilon_(d e,i) = P_e/(A_g E_c) (1 + e e_i\/r^2)$) \
#tab _Nilai $epsilon_0 = epsilon_"pe" + epsilon_(d e,i)$ tiap lapis ditampilkan pada tabel gaya lapis baja; tendon dengan $y_p$ sama digabung menjadi satu lapis._
{%- endif %}

Regangan lapis $i$, $Delta epsilon_i$, dan regangan total tendon, $epsilon_"ps"$:\
#custom-eq("[Huang & Hu, Eq. 3-151a, d]", $Delta epsilon_i = 0.003 (d_i - c)/c; quad epsilon_"ps" = epsilon_"pe" + epsilon_"de" + Delta epsilon_i$)

Tegangan strand, $f_"ps"$, dan tulangan, $f_s$:\
#custom-eq("[Huang & Hu, Ps. 3.6.2.1]", $f_"ps" = 196 500 epsilon_"ps" quad "untuk" epsilon_"ps" <= 0.0086$) \
#custom-eq("[Huang & Hu, Ps. 3.6.2.1]", $f_"ps" = 1860 - 0.276/(epsilon_"ps" - 0.007) quad "untuk" epsilon_"ps" > 0.0086$) \
#tab $f_s = E_s epsilon_s <= f_y$

Garis netral, $c$, dicari dengan metode biseksi (_bisection_) sampai $|C\/T - 1| <= 0.0001$ (konvergen pada iterasi ke-{{ sc.n_iter }}):

#table(
  columns: (auto, auto, auto, auto, auto),
  align: right,
  table.header[*Iterasi*][*$c$ (mm)*][*$C$ (kN)*][*$T$ (kN)*][*$C\/T$*],
{%- for it in sc.iterations %}
{%- if loop.index <= 5 or loop.last %}
  [{{ it.no }}], [{{ f(it.c, 2) }}], [{{ f(it.C, 0) }}], [{{ f(it.T, 0) }}], [{{ f(it.ratio, 4) }}],
{%- elif loop.index == 6 %}
  [⋮], [⋮], [⋮], [⋮], [⋮],
{%- endif %}
{%- endfor %}
)

Tinggi blok tegangan persegi ekuivalen, $a$ (pada $c$ = {{ f(sc.c, 1) }} #u("mm")):\
#tab $a = beta_1 c$ \
#tab $a = {{ f(mat.beta1, 3) }} dot {{ f(sc.c, 1) }} = {{ f(sc.a, 1) }}$ #u("mm")

Gaya tarik tiap lapis baja, $A_i f_i$, dan resultan gaya tekan beton, $C$:

#table(
  columns: (1fr, auto, auto, auto, auto, auto),
  align: (left, right, right, right, right, right),
  table.header[*Lapis*][*$d_i$ (mm)*][*$epsilon_0$ (‰)*][*$Delta epsilon$ (‰)*][*$f_i$ (MPa)*][*$A_i f_i$ (kN)*],
{%- for L in sc.layers %}
  [{{ L.name }}], [{{ f(L.d, 0) }}], [{{ f(L.e0 * 1000, 3) }}], [{{ f(L.d_eps * 1000, 3) }}], [{{ f(L.f, 1) }}], [{{ f(L.T, 0) }}],
{%- endfor %}
  [Beton tekan $C$ (pada $y_C$)], [{{ f(sc.y_C, 1) }}], [—], [—], [{{ f(sc.stress_block, 1) }}], [{{ f(sc.C, 0) }}],
)

#figure(image(bytes("{{ figs.strain }}"), format: "svg", width: 100%), caption: [Kompatibilitas regangan: garis netral $c$, regangan tiap lapis baja ($Delta epsilon_i$ linear dari $epsilon_"cu"$ = 0.003, ditambah regangan awal tendon $epsilon_"pe" + epsilon_"de"$), tegangan $f_i$, dan keseimbangan gaya $C = sum T$.])

Momen nominal, $M_n$ (terhadap serat tekan terluar):\
#custom-eq("[AASHTO 2020, 5.6.3.2.5]", $M_n = sum A_i f_i d_i - C y_C$) \
#tab $M_n = ({% for L in sc.layers %}{{ f(L.T, 0) }} dot {{ f(L.d, 0) }} + {% endfor %}0 - {{ f(sc.C, 0) }} dot {{ f(sc.y_C, 1) }}) times 10^(-3) = {{ f(sc.M_n, 1) }}$ #u("kN·m")

Regangan tarik neto, $epsilon_t$, dan faktor tahanan, $phi$:\
#tab $epsilon_t = 0.003 (d_t - c)/c$ \
#tab $epsilon_t = 0.003 ({{ f(sc.d_t, 0) }} - {{ f(sc.c, 1) }})/{{ f(sc.c, 1) }} = {{ f(sc.eps_t, 5) }} => phi = {{ f(sc.phi, 3) }}$

Tahanan lentur terfaktor, $M_r$:\
#tab $M_r = phi M_n$ \
#tab $M_r = {{ f(sc.phi, 3) }} dot {{ f(sc.M_n, 1) }} = {{ f(sc.M_r, 1) }}$ #u("kN·m")
{%- if r.flexure_governing == "approx" %}

#tab _Metode pendekatan menentukan; hasil kompatibilitas regangan sebagai pembanding ({{ f(sc.diff_pct, 1) }} %)._
{%- endif %}
{%- endif %}

=== Pemeriksaan lentur
Tahanan lentur terfaktor yang dipakai, $M_r$ ({{ "metode pendekatan" if r.flexure_governing == "approx" else "kompatibilitas regangan" }}):\
#tab $M_u <= M_r$ \
#tab $M_u = {{ f(i.M_u, 1) }} {{ "<=" if r.M_r_governing >= i.M_u else ">" }} M_r = {{ f(r.M_r_governing, 1) }}$ #u("kN·m") {{ okn(r.M_r_governing >= i.M_u) }}

=== Tulangan minimum
Serat tarik: serat {{ "bawah" if pos else "atas" }}.

Faktor variabilitas retak lentur, $gamma_1$:\
#tab $gamma_1 = {{ f(mr.gamma1, 1) }}$ {{ "(segmental pracetak)" if i.segment_type == "segmental_precast" else "(struktur lain)" }}

Faktor variabilitas prategang, $gamma_2$:\
#tab $gamma_2 = {{ f(mr.gamma2, 1) }}$ (_bonded tendon_)

Rasio kuat leleh terhadap kuat tarik tulangan, $gamma_3$:\
#tab $gamma_3 = {{ f(mr.gamma3, 2) }}$ {% if sec.A_ps > 0 %}(baja prategang){% else %}(tanpa tendon: AASHTO M 31/A615 Grade 60){% endif %}

Tegangan tekan akibat prategang efektif di serat tarik, $f_"cpe"$:\
{% if mr.fcpe_is_override -%}
#tab $f_"cpe" = {{ f(mr.fcpe, 3) }}$ #u("MPa") (input manual dari model; hitungan $P_e\/A_g + P_e e y\/I_g$ = {{ f(mr.fcpe_geo, 3) }} #u("MPa"))
{%- else -%}
#tab $f_"cpe" = P_e/A_g + (P_e e y)/I_g$ \
#tab $f_"cpe" = ({{ f(sec.P_e, 1) }} times 10^3)/{{ f(sec.A_g, 0) }} + ({{ f(sec.P_e, 1) }} times 10^3 dot {{ f(sec.e, 1) }} dot {{ f(sec.y_tension, 1) }})/({{ f(sec.I_g / 1e12, 4) }} times 10^12) = {{ f(mr.fcpe, 3) }}$ #u("MPa")
{%- endif %}

Modulus penampang terhadap serat tarik, $S_c$:\
#tab $S_c = I_g\/y$ \
#tab $S_c = ({{ f(sec.I_g / 1e12, 4) }} times 10^12)\/{{ f(sec.y_tension, 1) }} = {{ f(sec.S_tension / 1e9, 4) }} times 10^9$ #u("mm³")

Momen retak, $M_"cr"$:\
#custom-eq("[AASHTO 2020, Eq. 5.6.3.3-1]", $M_"cr" = gamma_3 (gamma_1 f_r + gamma_2 f_"cpe") S_c$) \
#tab $M_"cr" = {{ f(mr.gamma3, 1) }} ({{ f(mr.gamma1, 1) }} dot {{ f(mat.fr, 3) }} + {{ f(mr.gamma2, 1) }} dot {{ f(mr.fcpe, 3) }}) dot {{ f(sec.S_tension / 1e9, 4) }} times 10^9 times 10^(-6) = {{ f(mr.M_cr, 1) }}$ #u("kN·m")

Pemeriksaan tulangan minimum (5.6.3.3):\
#tab $M_r >= min(1.33 M_u, M_"cr")$ \
#tab $min(1.33 dot {{ f(i.M_u, 1) }}, {{ f(mr.M_cr, 1) }}) = {{ f(mr.M_min, 1) }} {{ "<=" if r.M_r_governing >= mr.M_min else ">" }} M_r = {{ f(r.M_r_governing, 1) }}$ #u("kN·m") {{ okn(r.M_r_governing >= mr.M_min) }}

== Torsi: Dimensi dan Syarat

#figure(image(bytes("{{ figs.torsion }}"), format: "svg", width: 100%), caption: [Sel tertutup (_closed cell_) untuk torsi: garis sumbu dinding ($A_o$, $p_h$), tebal efektif $b_e$, keliling luar ($A_"cp"$, $p_c$), dan pembagian tulangan longitudinal.])

Penampang ditinjau sebagai tabung berdinding tipis (_thin-walled tube_) pada garis sumbu dinding sel tertutup; flens kantilever diabaikan.

Tinggi garis sumbu sel, $h_"cl"$:\
#tab $h_"cl" = h - t_"atas"\/2 - t_"bawah"\/2$ \
#tab $h_"cl" = {{ f(i.h, 0) }} - {{ f(i.t_top, 0) }}\/2 - {{ f(i.t_bot, 0) }}\/2 = {{ f(tor.h_cl, 1) }}$ #u("mm")

Lebar garis sumbu sel di pelat atas dan pelat bawah, $w_"atas"$ dan $w_"bawah"$:\
#tab $w = b_"luar sel"(y) - t_"web,h"$ (lebar luar sel pada garis sumbu pelat dikurangi lebar horizontal web) \
#tab $w_"atas" = {{ f(tor.w_top_cl, 1) }}$ #u("mm"), #h(0.5em) $w_"bawah" = {{ f(tor.w_bot_cl, 1) }}$ #u("mm")

Panjang garis sumbu web, $ell_"web"$:\
#tab $ell_"web" = sqrt(h_"cl"^2 + ((w_"atas" - w_"bawah")\/2)^2)$ \
#tab $ell_"web" = sqrt({{ f(tor.h_cl, 1) }}^2 + (({{ f(tor.w_top_cl, 1) }} - {{ f(tor.w_bot_cl, 1) }})\/2)^2) = {{ f(tor.l_web_cl, 1) }}$ #u("mm")

Luas yang dilingkupi lintasan aliran geser (_shear flow path_), $A_o$:\
{% if tor.A_o_is_override -%}
#tab $A_o = {{ f(tor.A_o / 1e6, 4) }} times 10^6$ #u("mm²") (input manual)
{%- else -%}
#tab $A_o = (w_"atas" + w_"bawah")\/2 dot h_"cl"$ \
#tab $A_o = ({{ f(tor.w_top_cl, 1) }} + {{ f(tor.w_bot_cl, 1) }})\/2 dot {{ f(tor.h_cl, 1) }} = {{ f(tor.A_o / 1e6, 4) }} times 10^6$ #u("mm²")
{%- endif %}

Keliling garis sumbu sengkang tertutup (_closed stirrup_), $p_h$:\
{% if tor.p_h_is_override -%}
#tab $p_h = {{ f(tor.p_h, 0) }}$ #u("mm") (input manual)
{%- else -%}
#tab $p_h = w_"atas" + w_"bawah" + 2 ell_"web"$ \
#tab $p_h = {{ f(tor.w_top_cl, 1) }} + {{ f(tor.w_bot_cl, 1) }} + 2 dot {{ f(tor.l_web_cl, 1) }} = {{ f(tor.p_h, 0) }}$ #u("mm")
{%- endif %}

Luas yang dibatasi keliling luar beton, $A_"cp"$:\
{% if tor.A_cp_is_override -%}
#tab $A_"cp" = {{ f(tor.A_cp / 1e6, 4) }} times 10^6$ #u("mm²") (input manual)
{%- elif sec.psi_deg != 0 -%}
#tab $A_"cp" = A_"luar"$ (luas poligon luar beton) \
#tab $A_"cp" = {{ f(tor.A_cp / 1e6, 4) }} times 10^6$ #u("mm²")
{%- else -%}
#tab $A_"cp" = b_"atas" t_"atas" + b_"bawah" (h - t_"atas")$ \
#tab $A_"cp" = {{ f(i.b_top, 0) }} dot {{ f(i.t_top, 0) }} + {{ f(i.b_bot, 0) }} ({{ f(i.h, 0) }} - {{ f(i.t_top, 0) }}) = {{ f(tor.A_cp / 1e6, 4) }} times 10^6$ #u("mm²")
{%- endif %}

Keliling luar beton, $p_c$:\
{% if tor.p_c_is_override -%}
#tab $p_c = {{ f(tor.p_c, 0) }}$ #u("mm") (input manual)
{%- elif sec.psi_deg != 0 -%}
#tab $p_c$ = keliling poligon luar beton = {{ f(tor.p_c, 0) }} #u("mm")
{%- else -%}
#tab $p_c = b_"atas" + 2 t_"atas" + (b_"atas" - b_"bawah") + 2 (h - t_"atas") + b_"bawah"$ \
#tab $p_c = {{ f(i.b_top, 0) }} + 2 dot {{ f(i.t_top, 0) }} + ({{ f(i.b_top, 0) }} - {{ f(i.b_bot, 0) }}) + 2 ({{ f(i.h, 0) }} - {{ f(i.t_top, 0) }}) + {{ f(i.b_bot, 0) }} = {{ f(tor.p_c, 0) }}$ #u("mm")
{%- endif %}

Tebal dinding efektif, $b_e$:\
{% if tor.b_e_is_override -%}
#tab $b_e = {{ f(tor.b_e, 0) }}$ #u("mm") (input manual) \
{% else -%}
{%- set red = (f(i.d_duct, 0) ~ "\/2") if i.duct_grouted else f(i.d_duct, 0) -%}
#tab $b_e = min(t_"pelat tarik" - phi_"duct"{{ "\/2" if i.duct_grouted else "" }}, t_"web" - phi_"duct"{{ "\/2" if i.duct_grouted else "" }}, t_"pelat tekan")$ (C5.7.2.1) \
#tab $b_e = min({{ f(sec.t_tension_slab, 0) }} - {{ red }}, {{ f(i.t_web, 0) }} - {{ red }}, {{ f(sec.hf, 0) }}) = {{ f(tor.b_e, 0) }}$ #u("mm") \
{% endif -%}
#tab $b_e = {{ f(tor.b_e, 0) }} {{ "<=" if tor.be_ok else ">" }} A_"cp"\/p_c = {{ f(tor.be_limit, 0) }}$ #u("mm") {{ okn(tor.be_ok) }}

Tegangan tekan beton di sumbu berat akibat prategang, $f_"pc"$:\
#tab $f_"pc" = (P_e - N_u)\/A_g$ \
#tab $f_"pc" = ({{ f(sec.P_e, 1) }} - ({{ f(i.N_u, 1) }})) times 10^3 \/ {{ f(sec.A_g, 0) }} = {{ f(tor.f_pc, 3) }}$ #u("MPa")

Faktor tegangan torsi, $K$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.2.1-6]", $K = sqrt(1 + f_"pc"/(0.33 lambda sqrt(f'_c))) <= 2.0$) \
#tab $K = sqrt(1 + {{ f(tor.f_pc, 3) }}/(0.33 dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}))) = {{ f(tor.K, 3) }}$ \
#tab _($K$ dihitung dengan asumsi tegangan tarik serat terluar $<= 0.50 lambda sqrt(f'_c)$.)_

Momen retak torsi, $T_"cr"$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.2.1-5]", $T_"cr" = 0.33 K lambda sqrt(f'_c) dot 2 A_o b_e$) \
#tab $T_"cr" = 0.33 dot {{ f(tor.K, 3) }} dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}) dot 2 dot {{ f(tor.A_o / 1e6, 4) }} times 10^6 dot {{ f(tor.b_e, 0) }} times 10^(-6) = {{ f(tor.T_cr, 1) }}$ #u("kN·m")

Ambang torsi (_threshold torsion_), $0.25 phi T_"cr"$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.2.1-3]", $T_u > 0.25 phi T_"cr"$) \
#tab $0.25 phi T_"cr" = 0.25 dot {{ f(i.phi_v, 2) }} dot {{ f(tor.T_cr, 1) }} = {{ f(tor.T_lim, 1) }}$ #u("kN·m") \
#tab $T_u = {{ f(i.T_u, 1) }} {{ ">" if tor.required else "<=" }} {{ f(tor.T_lim, 1) }}$ #u("kN·m") → {% if tor.required %}*torsi harus diperhitungkan*.{% else %}*efek torsi boleh diabaikan*.{% endif %}

{% if sg is not none -%}
== Tahanan Geser — Prosedur Umum (Pasal 5.7.3)

#figure(image(bytes("{{ figs.shear }}"), format: "svg", width: 100%), caption: [Geser: elevasi web dengan sengkang, $d_v$ dan sudut retak diagonal $theta$, serta potongan melintang web (berskala).])

Ditinjau per web ({{ i.n_webs }} web vertikal); $M_u$, $A_"ps"$, $A_s$ dibagi {{ i.n_webs }}.

Gaya geser terfaktor per web, $V_u$:\
#tab $V_u = V_(u,"box")\/n$ \
#tab $V_u = {{ f(i.V_u, 1) }}\/{{ i.n_webs }} = {{ f(sg.V_u_web, 1) }}$ #u("kN")

Komponen vertikal prategang per web, $V_p$:\
#tab $V_p = V_(p,"box")\/n$ \
#tab $V_p = {{ f(i.V_p, 1) }}\/{{ i.n_webs }} = {{ f(sg.V_p_web, 1) }}$ #u("kN")

*Parameter geser*

Tinggi efektif ke titik berat gaya tarik, $d_e$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.2.8-2]", $d_e = (A_"ps" f_"ps" d_p + A_s f_y d_s)/(A_"ps" f_"ps" + A_s f_y)$) \
#tab $d_e = ({{ f(sec.A_ps, 0) }} dot {{ f(fl.fps, 1) }} dot {{ f(sec.d_p, 0) }} + {{ f(fl.As_used, 0) }} dot {{ f(i.fy, 0) }} dot {{ f(i.d_s, 0) }})/({{ f(sec.A_ps, 0) }} dot {{ f(fl.fps, 1) }} + {{ f(fl.As_used, 0) }} dot {{ f(i.fy, 0) }}) = {{ f(sg.d_e, 1) }}$ #u("mm")

Tinggi geser efektif, $d_v$:\
#custom-eq("[AASHTO 2020, 5.7.2.8]", $d_v = max(d_e - a/2, 0.9 d_e, 0.72 h)$) \
#tab $d_v = max({{ f(sg.d_e, 1) }} - {{ f(fl.a, 1) }}/2, 0.9 dot {{ f(sg.d_e, 1) }}, 0.72 dot {{ f(i.h, 0) }})$ \
#tab $d_v = max({{ f(sg.d_v_cands[0], 1) }}, {{ f(sg.d_v_cands[1], 1) }}, {{ f(sg.d_v_cands[2], 1) }}) = {{ f(sg.d_v, 1) }}$ #u("mm")

Lebar web efektif, $b_v$:\
{% if i.duct_grouted -%}
#tab $b_v = t_"web" = {{ f(sg.b_v, 0) }}$ #u("mm") (duct _grouted_, tidak direduksi{% if sec.psi_deg != 0 %}; tebal tegak lurus web, tanpa koreksi $cos psi${% endif %})
{%- else -%}
#tab $b_v = t_"web" - phi_"duct"$ (duct _ungrouted_) \
#tab $b_v = {{ f(i.t_web, 0) }} - {{ f(i.d_duct, 0) }} = {{ f(sg.b_v, 0) }}$ #u("mm")
{%- endif %}

Faktor reduksi akibat duct, $lambda_"duct"$:\
{% if i.duct_grouted -%}
#custom-eq("[AASHTO 2020, Eq. 5.7.3.3-5]", $lambda_"duct" = 1 - delta (phi_"duct"/b_w)^2, quad delta = 2.0$) \
#tab $lambda_"duct" = 1 - 2.0 ({{ f(i.d_duct, 0) }}/{{ f(i.t_web, 0) }})^2 = {{ f(sg.lambda_duct, 4) }}$
{%- else -%}
#tab $lambda_"duct" = 1.0$ (duct _ungrouted_ dengan $b_v$ direduksi, 5.7.3.3)
{%- endif %}
{% if tor.required %}
Geser efektif pada web akibat geser dan torsi, $V_"eff"$ (menggantikan $V_u$ pada $epsilon_s$, 5.7.3.4.2):\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.4.2-6]", $V_"eff" = V_u + (T_u d_s)/(2 A_o)$) \
#tab $V_"eff" = {{ f(sg.V_u_web, 1) }} + ({{ f(i.T_u, 1) }} times 10^6 dot {{ f(i.d_s, 0) }})/(2 dot {{ f(tor.A_o / 1e6, 4) }} times 10^6) times 10^(-3) = {{ f(sg.V_shear_eps, 1) }}$ #u("kN")
{% endif %}
Momen terfaktor per web, $|M_u|_"web"$ (tidak kurang dari $|V - V_p| d_v$):\
#tab $|M_u|_"web" = max(|M_u|\/n, |V - V_p| d_v)$ \
#tab $|M_u|_"web" = max({{ f(i.M_u, 1) }}\/{{ i.n_webs }}, |{{ f(sg.V_shear_eps, 1) }} - {{ f(sg.V_p_web, 1) }}| dot {{ f(sg.d_v, 1) }} times 10^(-3)) = {{ f(sg.M_u_web, 1) }}$ #u("kN·m")

Regangan tarik longitudinal neto, $epsilon_s$ (nilai per web):\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.4.2-4]", $epsilon_s = (|M_u|\/d_v + 0.5 N_u + |V_{{ '"eff"' if tor.required else 'u' }} - V_p| - A_"ps" f_"po")/(E_s A_s + E_p A_"ps")$) \
#tab dengan $f_"po" = 0.7 f_"pu"$ \
#tab Pembilang $= {{ f(sg.M_u_web, 1) }} times 10^6\/{{ f(sg.d_v, 1) }} + 0.5 ({{ f(i.N_u, 1) }}) times 10^3\/{{ i.n_webs }} + |{{ f(sg.V_shear_eps, 1) }} - {{ f(sg.V_p_web, 1) }}| times 10^3 - ({{ f(sec.A_ps, 0) }}\/{{ i.n_webs }}) dot 0.7 dot {{ f(i.fpu, 0) }}$ \
#tab Pembilang $= {{ f(sg.eps_s_num / 1e3, 1) }} times 10^3$ #u("N") \
#tab Penyebut $= {{ f(i.Es, 0) }} dot {{ f(i.A_s, 0) }}\/{{ i.n_webs }} + {{ f(i.Ep, 0) }} dot {{ f(sec.A_ps, 0) }}\/{{ i.n_webs }} = {{ f(sg.eps_s_den / 1e6, 1) }} times 10^6$ #u("N") \
#tab $epsilon_s = ({{ f(sg.eps_s_num / 1e3, 1) }} times 10^3)/({{ f(sg.eps_s_den / 1e6, 1) }} times 10^6) = {{ "%.6f" | format(sg.eps_s_raw) }}$
{%- if sg.eps_s_raw != sg.eps_s %} → dibatasi $0 <= epsilon_s <= 0.006$: $epsilon_s = {{ "%.6f" | format(sg.eps_s) }}${% endif %}

Sudut retak diagonal (strut tekan), $theta$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.4.2-3]", $theta = 29 + 3500 epsilon_s$) \
#tab $theta = 29 + 3500 dot {{ "%.6f" | format(sg.eps_s) }} = {{ f(sg.theta, 2) }}°$ \
#tab $cot theta = {{ f(sg.cot_theta, 4) }}$

Faktor geser beton, $beta$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.4.2-1]", $beta = 4.8/(1 + 750 epsilon_s)$) \
#tab $beta = 4.8/(1 + 750 dot {{ "%.6f" | format(sg.eps_s) }}) = {{ f(sg.beta, 4) }}$

*Tahanan geser*

Tahanan geser beton, $V_c$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.3-3]", $V_c = 0.083 beta lambda sqrt(f'_c) b_v d_v$) \
#tab $V_c = 0.083 dot {{ f(sg.beta, 4) }} dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}) dot {{ f(sg.b_v, 0) }} dot {{ f(sg.d_v, 1) }} times 10^(-3) = {{ f(sg.V_c, 1) }}$ #u("kN")

Ambang perlu tulangan transversal, $0.5 phi (V_c + V_p)$:\
#custom-eq("[AASHTO 2020, 5.7.2.3]", $V_u > 0.5 phi (V_c + V_p)$) \
#tab $0.5 phi (V_c + V_p) = 0.5 dot {{ f(i.phi_v, 2) }} ({{ f(sg.V_c, 1) }} + {{ f(sg.V_p_web, 1) }}) = {{ f(sg.transverse_limit, 1) }}$ #u("kN") \
#tab $V_u = {{ f(sg.V_u_web, 1) }} {{ ">" if sg.V_u_web > sg.transverse_limit else "<=" }} {{ f(sg.transverse_limit, 1) }}$ #u("kN") → tulangan transversal {{ "diperlukan" if sg.transverse_required else "tidak diperlukan" }}{% if tor.required and sg.V_u_web <= sg.transverse_limit %} (diperlukan karena torsi){% endif %}.

Luas tulangan geser perlu per spasi, $(A_v/s)_"perlu"$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.3-4]", $(A_v/s)_"perlu" = max(0, V_u\/phi - V_c - V_p)/(f_y d_v cot theta lambda_"duct")$) \
#tab $(A_v/s)_"perlu" = ({{ f(sg.V_u_web, 1) }}\/{{ f(i.phi_v, 2) }} - {{ f(sg.V_c, 1) }} - {{ f(sg.V_p_web, 1) }}) times 10^3/({{ f(i.fy, 0) }} dot {{ f(sg.d_v, 1) }} dot {{ f(sg.cot_theta, 4) }} dot {{ f(sg.lambda_duct, 4) }})$ \
#tab $(A_v/s)_"perlu" = {{ f(sg.Av_s_req, 4) }}$ #u("mm²/mm")

Luas satu kaki sengkang, $A_"kaki"$:\
#tab $A_"kaki" = pi d_b^2\/4$ \
#tab $A_"kaki" = pi dot {{ f(i.d_stirrup, 0) }}^2\/4 = {{ f(sg.A_bar, 1) }}$ #u("mm²")

Luas tulangan geser tersedia per spasi, $(A_v/s)_"tersedia"$:\
#tab $(A_v/s)_"tersedia" = n_"kaki" A_"kaki"\/s$ \
#tab $(A_v/s)_"tersedia" = {{ i.n_legs }} dot {{ f(sg.A_bar, 1) }}\/{{ f(i.s, 0) }} = {{ f(sg.Av_s_prov, 4) }}$ #u("mm²/mm")
{%- if not tor.required %} {{ okn(sg.Av_s_prov >= sg.Av_s_req) }}{% endif %}

Tahanan geser tulangan transversal, $V_s$:\
{% if tor.required -%}
#custom-eq("[AASHTO 2020, Eq. 5.7.3.3-4]", $V_s = (A_v\/s - 2 A_t\/s) f_y d_v cot theta lambda_"duct" >= 0$) \
#tab $V_s = ({{ f(sg.Av_s_prov, 4) }} - 2 dot {{ f(tor.At_s_req, 4) }}) dot {{ f(i.fy, 0) }} dot {{ f(sg.d_v, 1) }} dot {{ f(sg.cot_theta, 4) }} dot {{ f(sg.lambda_duct, 4) }} times 10^(-3) = {{ f(sg.V_s, 1) }}$ #u("kN") \
#tab _(sengkang dikurangi bagian yang dipakai untuk torsi, $A_t\/s$ dari Bab Torsi)_
{%- else -%}
#custom-eq("[AASHTO 2020, Eq. 5.7.3.3-4]", $V_s = (A_v f_y d_v cot theta lambda_"duct")/s$) \
#tab $V_s = {{ f(sg.Av_s_prov, 4) }} dot {{ f(i.fy, 0) }} dot {{ f(sg.d_v, 1) }} dot {{ f(sg.cot_theta, 4) }} dot {{ f(sg.lambda_duct, 4) }} times 10^(-3) = {{ f(sg.V_s, 1) }}$ #u("kN")
{%- endif %}

Tahanan geser nominal, $V_n$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.3-1, -2]", $V_n = min(V_c + V_s + V_p, 0.25 f'_c b_v d_v + V_p)$) \
#tab $V_n = min({{ f(sg.V_c, 1) }} + {{ f(sg.V_s, 1) }} + {{ f(sg.V_p_web, 1) }}, 0.25 dot {{ f(i.fc, 1) }} dot {{ f(sg.b_v, 0) }} dot {{ f(sg.d_v, 1) }} times 10^(-3) + {{ f(sg.V_p_web, 1) }})$ \
#tab $V_n = min({{ f(sg.V_n_sum, 1) }}, {{ f(sg.V_n_max, 1) }}) = {{ f(sg.V_n, 1) }}$ #u("kN")

Tahanan geser terfaktor, $phi V_n$:\
#tab $phi V_n = {{ f(i.phi_v, 2) }} dot {{ f(sg.V_n, 1) }} = {{ f(sg.phi_V_n, 1) }}$ #u("kN") \
#tab $V_u = {{ f(sg.V_u_web, 1) }} {{ "<=" if sg.phi_V_n >= sg.V_u_web else ">" }} phi V_n = {{ f(sg.phi_V_n, 1) }}$ #u("kN") (rasio {{ f(sg.ratio, 3) }}) {{ okn(sg.phi_V_n >= sg.V_u_web) }}

*Spasi dan tulangan minimum*

Tegangan geser terfaktor, $v_u$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.2.8-1]", $v_u = (|V_u - phi V_p|)/(phi b_v d_v)$) \
#tab $v_u = |{{ f(sg.V_u_web, 1) }} - {{ f(i.phi_v, 2) }} dot {{ f(sg.V_p_web, 1) }}| times 10^3/({{ f(i.phi_v, 2) }} dot {{ f(sg.b_v, 0) }} dot {{ f(sg.d_v, 1) }}) = {{ f(sg.v_u, 3) }}$ #u("MPa")

Spasi maksimum sengkang, $s_"max"$:\
{% if sg.v_u < 0.125 * i.fc -%}
#custom-eq("[AASHTO 2020, Eq. 5.7.2.6-1]", $v_u < 0.125 f'_c => s_"max" = 0.8 d_v <= 600 "mm"$) \
#tab $s_"max" = min(0.8 dot {{ f(sg.d_v, 1) }}, 600) = {{ f(sg.s_max, 0) }}$ #u("mm") \
{% else -%}
#custom-eq("[AASHTO 2020, Eq. 5.7.2.6-2]", $v_u >= 0.125 f'_c => s_"max" = 0.4 d_v <= 300 "mm"$) \
#tab $s_"max" = min(0.4 dot {{ f(sg.d_v, 1) }}, 300) = {{ f(sg.s_max, 0) }}$ #u("mm") \
{% endif -%}
#tab $s = {{ f(i.s, 0) }} {{ "<=" if i.s <= sg.s_max else ">" }} s_"max" = {{ f(sg.s_max, 0) }}$ #u("mm") {{ okn(i.s <= sg.s_max) }}

Luas tulangan transversal minimum per spasi, $A_(v,min)\/s$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.2.5-1]", $A_(v,min)\/s = 0.083 lambda sqrt(f'_c) b_v\/f_y$) \
#tab $A_(v,min)\/s = 0.083 dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}) dot {{ f(sg.b_v, 0) }}\/{{ f(i.fy, 0) }} = {{ f(sg.Av_s_min, 4) }}$ #u("mm²/mm") \
#tab $(A_v/s)_"tersedia" = {{ f(sg.Av_s_prov, 4) }} {{ ">=" if sg.Av_s_prov >= sg.Av_s_min else "<" }} {{ f(sg.Av_s_min, 4) }}$ #u("mm²/mm") {{ okn(sg.Av_s_prov >= sg.Av_s_min) }}

{% if tor.required -%}
== Tahanan Torsi — Prosedur Umum (Pasal 5.7.3.6)

Luas tulangan torsi per spasi per dinding, $(A_t/s)_"perlu"$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.6.2-1]", $(A_t/s)_"perlu" = T_u/(phi 2 A_o f_y cot theta lambda_"duct")$) \
#tab $(A_t/s)_"perlu" = ({{ f(i.T_u, 1) }} times 10^6)/({{ f(i.phi_v, 2) }} dot 2 dot {{ f(tor.A_o / 1e6, 4) }} times 10^6 dot {{ f(i.fy, 0) }} dot {{ f(sg.cot_theta, 4) }} dot {{ f(sg.lambda_duct, 4) }}) = {{ f(tor.At_s_req, 4) }}$ #u("mm²/mm")

Kebutuhan kaki sengkang luar (_outer stirrup leg_) akibat geser + torsi, $(A_v\/s)\/n_"kaki" + A_t\/s$ ($n_"kaki"$ = {{ i.n_legs }} per web):\
#custom-eq("[AASHTO 2020, 5.7.3.6.1]", $(A_v\/s)\/n_"kaki" + A_t\/s <= A_"kaki"\/s$) \
#tab $(A_v\/s)\/n_"kaki" + A_t\/s = {{ f(tor.Av_s_per_leg, 4) }} + {{ f(tor.At_s_req, 4) }} = {{ f(tor.leg_req, 4) }}$ #u("mm²/mm") \
#tab $A_"kaki"\/s = {{ f(sg.A_bar, 1) }}\/{{ f(i.s, 0) }} = {{ f(tor.leg_prov, 4) }}$ #u("mm²/mm") \
#tab ${{ f(tor.leg_req, 4) }} {{ "<=" if tor.leg_prov >= tor.leg_req else ">" }} {{ f(tor.leg_prov, 4) }}$ (rasio {{ f(tor.leg_req / tor.leg_prov, 3) }}) {{ okn(tor.leg_prov >= tor.leg_req) }}

Spasi maksimum sengkang torsi, $s_"max"$ (batas 300 mm, konservatif):\
#tab $s_"max" = min({{ f(sg.s_max, 0) }}, 300) = {{ f(tor.s_max, 0) }}$ #u("mm") \
#tab $s = {{ f(i.s, 0) }} {{ "<=" if i.s <= tor.s_max else ">" }} {{ f(tor.s_max, 0) }}$ #u("mm") {{ okn(i.s <= tor.s_max) }}

Luas tulangan longitudinal torsi, $A_ell$ (tambahan terhadap lentur):\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.6.3-2]", $A_ell = (T_n p_h)/(2 A_o f_y), quad T_n = T_u\/phi$) \
#tab $A_ell = ({{ f(i.T_u, 1) }}\/{{ f(i.phi_v, 2) }}) times 10^6 dot {{ f(tor.p_h, 0) }}/(2 dot {{ f(tor.A_o / 1e6, 4) }} times 10^6 dot {{ f(i.fy, 0) }}) = {{ f(tor.A_l, 0) }}$ #u("mm²") \
#tab Pembagian $A_ell$ ke sisi sel: lihat bagian Pembagian Tulangan Longitudinal.
{%- endif %}

== Tulangan Longitudinal akibat Geser (Pasal 5.7.3.5)
Ditinjau untuk seluruh box ($phi_f = phi$ lentur, $phi_c = {{ f(i.phi_c, 2) }}$).

Tahanan geser tulangan seluruh box, $V_s$:\
#tab $V_s = min(n V_(s,"web"), V_u\/phi)$ \
#tab $V_s = min({{ i.n_webs }} dot {{ f(sg.V_s, 1) }}, {{ f(i.V_u, 1) }}\/{{ f(i.phi_v, 2) }}) = {{ f(r.longitudinal.V_s_total, 1) }}$ #u("kN")

Kebutuhan gaya tarik tulangan longitudinal, $T_"perlu"$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.3.5-1]", $T_"perlu" = (|M_u|)/(d_v phi_f) + 0.5 N_u/phi_c + (|V_u/phi - V_p| - 0.5 V_s) cot theta$) \
#tab $T_"perlu" = {{ f(i.M_u, 1) }} times 10^3/({{ f(sg.d_v, 1) }} dot {{ f(r.longitudinal.phi_f, 2) }}) + 0.5 ({{ f(i.N_u, 1) }})\/{{ f(i.phi_c, 2) }} + (|{{ f(i.V_u, 1) }}\/{{ f(i.phi_v, 2) }} - {{ f(i.V_p, 1) }}| - 0.5 dot {{ f(r.longitudinal.V_s_total, 1) }}) dot {{ f(sg.cot_theta, 4) }}$ \
#tab $T_"perlu" = {{ f(r.longitudinal.demand, 1) }}$ #u("kN")

Tahanan tarik tulangan longitudinal sisi tarik lentur, $T_"ada"$:\
#tab $T_"ada" = A_"ps" f_"ps" + A_s f_y$ \
#tab $T_"ada" = ({{ f(sec.A_ps, 0) }} dot {{ f(fl.fps, 1) }} + {{ f(i.A_s, 0) }} dot {{ f(i.fy, 0) }}) times 10^(-3) = {{ f(r.longitudinal.capacity, 1) }}$ #u("kN") \
#tab $T_"ada" = {{ f(r.longitudinal.capacity, 1) }} {{ ">=" if r.longitudinal.capacity >= r.longitudinal.demand else "<" }} T_"perlu" = {{ f(r.longitudinal.demand, 1) }}$ #u("kN") (rasio {{ f(r.longitudinal.ratio, 3) }}) {{ okn(r.longitudinal.capacity >= r.longitudinal.demand) }}
{%- endif %}

{% if ss is not none -%}
== Tahanan Geser — Prosedur Segmental (Pasal 5.12.5.3.8)

#figure(image(bytes("{{ figs.shear }}"), format: "svg", width: 100%), caption: [Geser: elevasi web dengan sengkang, $d_v$ dan sudut retak diagonal $theta$, serta potongan melintang web (berskala).])

Ditinjau untuk seluruh box; $V_p$ dikurangkan dari beban (5.12.5.3.8b).

*Parameter geser*

Tinggi efektif, $d$:\
#custom-eq("[AASHTO 2020, 5.12.5.3.8a]", $d = max(0.8 h, d_p)$) \
#tab $d = max(0.8 dot {{ f(i.h, 0) }}, {{ f(sec.d_p, 0) }}) = {{ f(ss.d, 0) }}$ #u("mm")

Lebar web efektif (jumlah semua web), $b_v$:\
#tab $b_v = n t_"web"$ \
#tab $b_v = {{ i.n_webs }} dot {{ f(i.t_web, 0) }} = {{ f(ss.b_v, 0) }}$ #u("mm")

Tegangan tekan beton di sumbu berat akibat prategang, $f_"pc"$:\
#tab $f_"pc" = (P_e - N_u)\/A_g = {{ f(ss.f_pc, 3) }}$ #u("MPa")

Faktor tegangan, $K$:\
#custom-eq("[AASHTO 2020, Eq. 5.12.5.3.8c-5]", $K = sqrt(1 + f_"pc"/(0.166 lambda sqrt(f'_c))) <= 2.0$) \
#tab $K = sqrt(1 + {{ f(ss.f_pc, 3) }}/(0.166 dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}))) = {{ f(ss.K_raw, 3) }} => K = {{ f(ss.K, 3) }}$

Gaya geser terfaktor prosedur segmental, $V_u^ast$:\
#tab $V_u^ast = V_u - V_p$ \
#tab $V_u^ast = {{ f(i.V_u, 1) }} - {{ f(i.V_p, 1) }} = {{ f(ss.V_u_star, 1) }}$ #u("kN")

*Tahanan geser*

Tahanan geser beton, $V_c$:\
#custom-eq("[AASHTO 2020, Eq. 5.12.5.3.8c-3]", $V_c = 0.166 K lambda sqrt(f'_c) b_v d$) \
#tab $V_c = 0.166 dot {{ f(ss.K, 3) }} dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}) dot {{ f(ss.b_v, 0) }} dot {{ f(ss.d, 0) }} times 10^(-3) = {{ f(ss.V_c, 1) }}$ #u("kN")

Ambang perlu tulangan transversal, $0.5 phi V_c$:\
#custom-eq("[AASHTO 2020, 5.12.5.3.8c]", $V_u^ast > 0.5 phi V_c$) \
#tab $0.5 phi V_c = 0.5 dot {{ f(i.phi_v, 2) }} dot {{ f(ss.V_c, 1) }} = {{ f(ss.transverse_limit, 1) }}$ #u("kN") \
#tab $V_u^ast = {{ f(ss.V_u_star, 1) }} {{ ">" if ss.V_u_star > ss.transverse_limit else "<=" }} {{ f(ss.transverse_limit, 1) }}$ #u("kN") → tulangan transversal {{ "diperlukan" if ss.transverse_required else "tidak diperlukan" }}.

Luas tulangan geser perlu per spasi (semua web), $(A_v/s)_"perlu"$:\
#custom-eq("[AASHTO 2020, Eq. 5.12.5.3.8c-4]", $(A_v/s)_"perlu" = max(0, V_u^ast\/phi - V_c)/(f_y d)$) \
#tab $(A_v/s)_"perlu" = ({{ f(ss.V_u_star, 1) }}\/{{ f(i.phi_v, 2) }} - {{ f(ss.V_c, 1) }}) times 10^3\/({{ f(i.fy, 0) }} dot {{ f(ss.d, 0) }}) = {{ f(ss.Av_s_req, 4) }}$ #u("mm²/mm")

Luas tulangan geser tersedia per spasi (semua web), $(A_v/s)_"tersedia"$:\
#tab $(A_v/s)_"tersedia" = n dot n_"kaki" A_"kaki"\/s, quad n_"kaki" = {{ i.n_legs }}, quad A_"kaki" = pi d_b^2\/4 = {{ f(ss.A_bar, 1) }}$ #u("mm²") \
#tab $(A_v/s)_"tersedia" = {{ i.n_webs }} dot 2 dot {{ f(ss.A_bar, 1) }}\/{{ f(i.s, 0) }} = {{ f(ss.Av_s_prov, 4) }}$ #u("mm²/mm")
{%- if not tor.required %} {{ okn(ss.Av_s_prov >= ss.Av_s_req) }}{% endif %}

Tahanan geser tulangan transversal, $V_s$:\
#custom-eq("[AASHTO 2020, Eq. 5.12.5.3.8c-4]", $V_s = (A_v f_y d)/s$) \
#tab $V_s = {{ f(ss.Av_s_prov, 4) }} dot {{ f(i.fy, 0) }} dot {{ f(ss.d, 0) }} times 10^(-3) = {{ f(ss.V_s, 1) }}$ #u("kN")

Tahanan geser nominal, $V_n$:\
#custom-eq("[AASHTO 2020, Eq. 5.12.5.3.8c-1, -2]", $V_n = min(V_c + V_s, 1.0 lambda sqrt(f'_c) b_v d)$) \
#tab $V_n = min({{ f(ss.V_c, 1) }} + {{ f(ss.V_s, 1) }}, 1.0 dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}) dot {{ f(ss.b_v, 0) }} dot {{ f(ss.d, 0) }} times 10^(-3))$ \
#tab $V_n = min({{ f(ss.V_n_sum, 1) }}, {{ f(ss.V_n_max, 1) }}) = {{ f(ss.V_n, 1) }}$ #u("kN")

Tahanan geser terfaktor, $phi V_n$:\
#tab $phi V_n = {{ f(i.phi_v, 2) }} dot {{ f(ss.V_n, 1) }} = {{ f(ss.phi_V_n, 1) }}$ #u("kN") \
#tab $V_u^ast = {{ f(ss.V_u_star, 1) }} {{ "<=" if ss.phi_V_n >= ss.V_u_star else ">" }} phi V_n = {{ f(ss.phi_V_n, 1) }}$ #u("kN") (rasio {{ f(ss.ratio, 3) }}) {{ okn(ss.phi_V_n >= ss.V_u_star) }}

*Spasi dan tulangan minimum*

Tegangan geser terfaktor, $v_u$:\
#tab $v_u = V_u^ast\/(phi b_v d)$ \
#tab $v_u = {{ f(ss.V_u_star, 1) }} times 10^3\/({{ f(i.phi_v, 2) }} dot {{ f(ss.b_v, 0) }} dot {{ f(ss.d, 0) }}) = {{ f(ss.v_u, 3) }}$ #u("MPa")

Spasi maksimum sengkang, $s_"max"$:\
{% if ss.v_u < 0.125 * i.fc -%}
#custom-eq("[AASHTO 2020, Eq. 5.7.2.6-1]", $v_u < 0.125 f'_c => s_"max" = 0.8 d <= 600 "mm"$) \
#tab $s_"max" = min(0.8 dot {{ f(ss.d, 0) }}, 600) = {{ f(ss.s_max, 0) }}$ #u("mm") \
{% else -%}
#custom-eq("[AASHTO 2020, Eq. 5.7.2.6-2]", $v_u >= 0.125 f'_c => s_"max" = 0.4 d <= 300 "mm"$) \
#tab $s_"max" = min(0.4 dot {{ f(ss.d, 0) }}, 300) = {{ f(ss.s_max, 0) }}$ #u("mm") \
{% endif -%}
#tab $s = {{ f(i.s, 0) }} {{ "<=" if i.s <= ss.s_max else ">" }} s_"max" = {{ f(ss.s_max, 0) }}$ #u("mm") {{ okn(i.s <= ss.s_max) }}

Luas tulangan transversal minimum per spasi, $A_(v,min)\/s$:\
#custom-eq("[AASHTO 2020, Eq. 5.7.2.5-1]", $A_(v,min)\/s = 0.083 lambda sqrt(f'_c) b_v\/f_y$) \
#tab $A_(v,min)\/s = 0.083 dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}) dot {{ f(ss.b_v, 0) }}\/{{ f(i.fy, 0) }} = {{ f(ss.Av_s_min, 4) }}$ #u("mm²/mm") \
#tab $(A_v/s)_"tersedia" = {{ f(ss.Av_s_prov, 4) }} {{ ">=" if ss.Av_s_prov >= ss.Av_s_min else "<" }} {{ f(ss.Av_s_min, 4) }}$ #u("mm²/mm") {{ okn(ss.Av_s_prov >= ss.Av_s_min) }}

{% if tor.required -%}
== Tahanan Torsi — Prosedur Segmental (Pasal 5.12.5.3.8d)

Tegangan gabungan geser dan torsi (batas dimensi penampang):\
#custom-eq("[AASHTO 2020, Eq. 5.12.5.3.8c-6]", $V_u^ast/(b_v d) + T_u/(2 A_o b_e) <= 1.25 lambda sqrt(f'_c)$) \
#tab $V_u^ast/(b_v d) + T_u/(2 A_o b_e) = ({{ f(ss.V_u_star, 1) }} times 10^3)/({{ f(ss.b_v, 0) }} dot {{ f(ss.d, 0) }}) + ({{ f(i.T_u, 1) }} times 10^6)/(2 dot {{ f(tor.A_o / 1e6, 4) }} times 10^6 dot {{ f(tor.b_e, 0) }}) = {{ f(tor.stress_combo, 3) }}$ #u("MPa") \
#tab $1.25 lambda sqrt(f'_c) = 1.25 dot {{ f(i.lam, 2) }} dot sqrt({{ f(i.fc, 1) }}) = {{ f(tor.stress_limit, 3) }}$ #u("MPa") \
#tab ${{ f(tor.stress_combo, 3) }} {{ "<=" if tor.stress_combo <= tor.stress_limit else ">" }} {{ f(tor.stress_limit, 3) }}$ #u("MPa") {{ okn(tor.stress_combo <= tor.stress_limit) }}

Luas tulangan torsi per spasi per dinding, $A_t\/s$:\
#custom-eq("[AASHTO 2020, Eq. 5.12.5.3.8d-1, -2]", $A_t\/s = T_u/(phi 2 A_o f_y)$) \
#tab $A_t\/s = ({{ f(i.T_u, 1) }} times 10^6)/({{ f(i.phi_v, 2) }} dot 2 dot {{ f(tor.A_o / 1e6, 4) }} times 10^6 dot {{ f(i.fy, 0) }}) = {{ f(tor.At_s_req, 4) }}$ #u("mm²/mm")

Kebutuhan kaki sengkang luar (_outer stirrup leg_) akibat geser + torsi, $(A_v\/s)\/n_"kaki" + A_t\/s$:\
#tab $(A_v\/s)$ segmental adalah kebutuhan seluruh box, dibagi ke semua kaki sengkang: $n_"kaki,total" = n_"kaki" n = {{ i.n_legs }} dot {{ i.n_webs }} = {{ i.n_legs * i.n_webs }}$ \
#tab $(A_v\/s)\/n_"kaki" + A_t\/s = {{ f(tor.Av_s_per_leg, 4) }} + {{ f(tor.At_s_req, 4) }} = {{ f(tor.leg_req, 4) }}$ #u("mm²/mm") \
#tab $A_"kaki"\/s = {{ f(ss.A_bar, 1) }}\/{{ f(i.s, 0) }} = {{ f(tor.leg_prov, 4) }}$ #u("mm²/mm") \
#tab ${{ f(tor.leg_req, 4) }} {{ "<=" if tor.leg_prov >= tor.leg_req else ">" }} {{ f(tor.leg_prov, 4) }}$ (rasio {{ f(tor.leg_req / tor.leg_prov, 3) }}) {{ okn(tor.leg_prov >= tor.leg_req) }}

Spasi maksimum sengkang torsi, $s_"max"$:\
#tab $s_"max" = min({{ f(ss.s_max, 0) }}, 300) = {{ f(tor.s_max, 0) }}$ #u("mm") \
#tab $s = {{ f(i.s, 0) }} {{ "<=" if i.s <= tor.s_max else ">" }} {{ f(tor.s_max, 0) }}$ #u("mm") {{ okn(i.s <= tor.s_max) }}

Luas tulangan longitudinal torsi, $A_ell$:\
#custom-eq("[AASHTO 2020, Eq. 5.12.5.3.8d-3]", $A_ell >= (T_u p_h)/(2 phi A_o f_y)$) \
#tab $A_ell = ({{ f(i.T_u, 1) }} times 10^6 dot {{ f(tor.p_h, 0) }})/(2 dot {{ f(i.phi_v, 2) }} dot {{ f(tor.A_o / 1e6, 4) }} times 10^6 dot {{ f(i.fy, 0) }}) = {{ f(tor.A_l, 0) }}$ #u("mm²") \
#tab Di zona tekan lentur boleh direduksi $A_"red" = M_u\/(0.9 d_e f_y)$ (5.12.5.3.8d-4).{% if i.segment_type == "segmental_precast" %} Pada box segmental pracetak, $A_ell$ harus dipenuhi oleh tendon yang menerus melintasi sambungan.{% endif %}
{%- endif %}
{%- endif %}

{% set rb = r.rebar -%}
== Pembagian Tulangan Longitudinal
Pembagian untuk detail penulangan; tahanan lentur dan geser tetap memakai $A_s$ total.
{% if tor.required %}
{% if rb.Al_ratios_manual -%}
Proporsi $A_ell$ untuk tiap sisi sel, $r$ (input manual):\
#tab $r_"atas" = {{ f(rb.ratio_top, 4) }}$ \
#tab $r_"bawah" = {{ f(rb.ratio_bot, 4) }}$ \
#tab $r_"web kiri" = {{ f(rb.ratio_web_left, 4) }}$ \
#tab $r_"web kanan" = {{ f(rb.ratio_web_right, 4) }}$
{%- else -%}
Proporsi $A_ell$ untuk pelat atas, $r_"atas"$:\
#tab $r_"atas" = w_"atas"\/p_(h,"geo")$ \
#tab $r_"atas" = {{ f(tor.w_top_cl, 1) }}\/{{ f(tor.p_h_geo, 0) }} = {{ f(rb.ratio_top, 4) }}$

Proporsi $A_ell$ untuk pelat bawah, $r_"bawah"$:\
#tab $r_"bawah" = w_"bawah"\/p_(h,"geo")$ \
#tab $r_"bawah" = {{ f(tor.w_bot_cl, 1) }}\/{{ f(tor.p_h_geo, 0) }} = {{ f(rb.ratio_bot, 4) }}$

Proporsi $A_ell$ untuk web kiri dan web kanan, $r_"web kiri"$ dan $r_"web kanan"$:\
#tab $r_"web kiri" = r_"web kanan" = ell_"web"\/p_(h,"geo")$ \
#tab $r_"web kiri" = r_"web kanan" = {{ f(tor.l_web_cl, 1) }}\/{{ f(tor.p_h_geo, 0) }} = {{ f(rb.ratio_web_left, 4) }}$
{%- endif %}

Luas tulangan longitudinal torsi per sisi sel, $A_(ell,"sisi")$:\
#tab $A_(ell,"sisi") = r_"sisi" A_ell, quad A_ell = {{ f(tor.A_l, 0) }}$ #u("mm²")

#align(center, table(
  columns: (auto, auto, auto),
  align: (left, right, right),
  table.header[*Sisi sel*][*Proporsi $r$*][*$A_ell$ (mm²)*],
  [Pelat atas], [{{ f(rb.ratio_top, 4) }}], [{{ f(rb.A_l_top, 0) }}],
  [Pelat bawah], [{{ f(rb.ratio_bot, 4) }}], [{{ f(rb.A_l_bot, 0) }}],
  [Web kiri], [{{ f(rb.ratio_web_left, 4) }}], [{{ f(rb.A_l_web_left, 0) }}],
  [Web kanan], [{{ f(rb.ratio_web_right, 4) }}], [{{ f(rb.A_l_web_right, 0) }}],
  [*Total*], [*{{ f(rb.ratio_top + rb.ratio_bot + rb.ratio_web_left + rb.ratio_web_right, 4) }}*], [*{{ f(tor.A_l, 0) }}*],
))
{% endif %}
{% if rb.tension_slab == "top" -%}
Porsi $A_s$ pelat atas di kantilever, $r_"kant"$:\
{% if rb.As_ratio_manual -%}
#tab $r_"kant" = {{ f(rb.ratio_cantilever, 4) }}$ (input manual)
{%- else -%}
#tab $r_"kant" = 2 b_"kant"\/b_"atas"$ \
#tab $r_"kant" = 2 dot {{ f(sec.b_cant, 0) }}\/{{ f(i.b_top, 0) }} = {{ f(rb.ratio_cantilever, 4) }}$
{%- endif %}

Luas tulangan non-prategang di kedua kantilever, $A_"s,kantilever"$:\
#tab $A_"s,kantilever" = r_"kant" A_s$ \
#tab $A_"s,kantilever" = {{ f(rb.ratio_cantilever, 4) }} dot {{ f(i.A_s, 0) }} = {{ f(rb.A_s_cantilever, 0) }}$ #u("mm²")

Luas tulangan non-prategang pelat atas di dalam sel, $A_"s,sel"$:\
#tab $A_"s,sel" = A_s - A_"s,kantilever"$ \
#tab $A_"s,sel" = {{ f(i.A_s, 0) }} - {{ f(rb.A_s_cantilever, 0) }} = {{ f(rb.A_s_cell, 0) }}$ #u("mm²")
{%- if tor.required %}

Total tulangan longitudinal pelat atas di dalam sel, $A_"s,sel" + A_(ell,"atas")$:\
#tab $A_"s,sel" + A_(ell,"atas") = {{ f(rb.A_s_cell, 0) }} + {{ f(rb.A_l_top, 0) }} = {{ f(rb.A_s_tension_total, 0) }}$ #u("mm²")
{%- endif %}
{%- else -%}
Luas tulangan non-prategang pelat bawah, $A_s$ (seluruhnya di dalam sel):\
#tab $A_s = {{ f(i.A_s, 0) }}$ #u("mm²")
{%- if tor.required %}

Total tulangan longitudinal pelat bawah, $A_s + A_(ell,"bawah")$:\
#tab $A_s + A_(ell,"bawah") = {{ f(i.A_s, 0) }} + {{ f(rb.A_l_bot, 0) }} = {{ f(rb.A_s_tension_total, 0) }}$ #u("mm²")
{%- endif %}
{%- endif %}
{% if tor.required %}
#tab Spasi batang keliling $<= 450$ mm, minimal satu batang per sudut sengkang.
{% endif %}

== Resume Tulangan
{% if i.bar_mode == "spacing" -%}
Mode penulangan: *input spasi → diameter*. Diameter dipilih otomatis (D13–D32) sebagai diameter terkecil yang memenuhi kebutuhan pada spasi input: tulangan longitudinal pelat (termasuk porsi $A_ell$ pelat) pada spasi {{ f(i.s_slab_bar, 0) }} mm, tulangan longitudinal web pada spasi {{ f(i.s_web_bar, 0) }} mm, $A_t$ pelat pada spasi {{ f(i.s_at, 0) }} mm, sengkang web pada spasi input.
{%- elif i.bar_mode == "diameter" -%}
Mode penulangan: *input diameter → spasi*. Spasi dihitung dari diameter input (pelat D{{ f(i.D_slab_bar, 0) }}, web D{{ f(i.D_web_bar, 0) }}, $A_t$ pelat D{{ f(i.D_at, 0) }}, sengkang D{{ f(i.d_stirrup, 0) }}) lalu dibulatkan ke bawah kelipatan 50 mm, dibatasi $s_"max"$ dan spasi minimum $D + max(1.5 D, 38)$ mm (5.10.3.1.2). Longitudinal: $n_"perlu" = ceil(A_"perlu"\/A_D)$, $s = floor(ell\/(n_"perlu" - 1))_50$; transversal: $s = floor(A_D\/q)_50 <= s_"max"$.
{%- else -%}
Mode penulangan: *cek* (diameter dan spasi diinput): pelat D{{ f(i.D_slab_bar, 0) }}–{{ f(i.s_slab_bar, 0) }}, web D{{ f(i.D_web_bar, 0) }}–{{ f(i.s_web_bar, 0) }}, $A_t$ pelat D{{ f(i.D_at, 0) }}–{{ f(i.s_at, 0) }}, sengkang D{{ f(i.d_stirrup, 0) }}–{{ f(i.s, 0) }}; baris yang kurang ikut tercatat NOT OK pada rekapitulasi.
{%- endif %} Sesuai Pasal 5.7.3.6.3, $A_ell$ didistribusikan pada web terluar serta pelat atas dan bawah box (perimeter luar; tidak di kantilever). Untuk penampang berongga, tulangan transversal torsi $A_t$ dipasang pada setiap web terluar dan setiap flens yang membentuk sel tertutup (C5.7.3.6.2, C5.12.5.3.8d), sehingga $A_t\/s$ juga dibutuhkan di pelat atas dan bawah sel dan disambung menerus dengan sengkang web (menerus dengan kait 135°, Pasal 5.10.8.2.6d). Jumlah batang $n = floor(ell\/s) + 1$. Pada mode desain, bila D32 tunggal tidak cukup (atau spasi di bawah minimum) dipakai *bundle 2 batang* (5.10.3.1.5; spasi minimum memakai diameter ekuivalen $sqrt(2) D$, ditulis "2D"), dan kaki sengkang per web ditambah otomatis (kaki dalam hanya menahan geser; torsi pada kaki luar).

#text(size: 9pt)[#table(
  columns: (1fr, auto, auto, auto, auto, auto),
  align: (left, right, right, center, right, center),
  table.header[*Lokasi*][*$ell$ (mm)*][*Perlu (mm²)*][*Penulangan*][*Terpasang (mm²)*][*Status*],
{%- for row in r.schedule %}
{%- if row.zone in ("stirrup", "at_top", "at_bot") %}
  [{{ row.location }}], [—], [{{ f(row.A_req, 1) }}], [{% if row.D %}D{{ f(row.D, 0) }}–{{ f(row.spacing, 0) }}{% else %}—{% endif %}], [{{ f(row.A_prov, 1) }}], [{{ row.status }}],
{%- else %}
  [{{ row.location }}], [{{ f(row.length, 0) }}], [{{ f(row.A_req, 0) }}], [{% if row.D %}{{ row.n }} {% if row.bundle > 1 %}{{ row.bundle }}{% endif %}D{{ f(row.D, 0) }}–{{ f(row.spacing, 0) }}{% else %}—{% endif %}], [{{ f(row.A_prov, 0) }}], [{{ row.status }}],
{%- endif %}
{%- endfor %}
)]

#tab _Sengkang dan $A_t$ pelat: kolom Perlu = kebutuhan luas satu batang pada spasi hasil ($q s$), Terpasang = luas satu batang._

{% set sd = r.stirrup_design -%}
{% if sd -%}
Kebutuhan tulangan transversal per kaki sengkang web, $q$:\
#tab $q = max(q_"geser(+torsi)", (A_v\/s)_"min"\/n_"kaki")$ \
#tab $q = max({{ f(sd.q_shear, 4) }}, {{ f(sd.q_min, 4) }}) = {{ f(sd.q, 4) }}$ #u("mm²/mm") \
#tab $s_"max"$ = {{ f(sd.s_max, 0) }} #u("mm") (5.7.2.6{% if r.torsion.required %}, torsi{% endif %})

Batas atas geser, $V_n$ maks ({% if sg %}5.7.3.3-2: $0.25 f'_c b_v d_v + V_p$ per web{% else %}5.12.5.3.8c: $1.0 lambda sqrt(f'_c) b_v d$ seluruh box{% endif %}):\
#tab $V_u\/phi = {{ f(sd.vn_demand, 1) }} {{ "<=" if not sd.vn_exceeded else ">" }} V_"n,maks" = {{ f(sd.vn_max, 1) }}$ #u("kN"){% if sd.vn_exceeded %} → *V_n,maks terlampaui: penampang perlu diperbesar* (penambahan kaki/diameter sengkang tidak menolong){% endif %} {{ okn(not sd.vn_exceeded) }}

Sengkang web terpasang (mode {{ sd.mode }}, {{ sd.n_legs }} kaki per web{% if sd.n_legs > i.n_legs_min | default(sd.n_legs) %}; dinaikkan otomatis dari minimum {{ i.n_legs_min }} karena D32 / spasi minimum tidak cukup{% endif %}):\
{% if sd.mode == "spacing" -%}
#tab D terkecil dengan $A_D >= q s = {{ f(sd.q, 4) }} dot {{ f(sd.s, 0) }} = {{ f(sd.q * sd.s, 1) }}$ #u("mm²") → D{{ f(sd.D, 0) }} ($A_D$ = {{ f(sd.A_bar, 1) }} mm²) {{ okn(sd.ok) }}
{%- elif sd.mode == "diameter" -%}
#tab $s = floor(A_D\/q)_50 = floor({{ f(sd.A_bar, 1) }}\/{{ f(sd.q, 4) }})_50 <= s_"max"$ → $s$ = {{ f(sd.s, 0) }} #u("mm") (D{{ f(sd.D, 0) }}) {{ okn(sd.ok) }}
{%- else -%}
#tab $A_D\/s = {{ f(sd.A_bar, 1) }}\/{{ f(sd.s, 0) }} = {{ f(sd.A_bar / sd.s, 4) }} {{ ">=" if sd.ok else "<" }} q = {{ f(sd.q, 4) }}$ #u("mm²/mm") {{ okn(sd.ok) }}
{%- endif %}
{% if sd.mode != "check" %}
#tab _Kapasitas geser, torsi, dan 5.7.3.5 di atas dihitung dengan sengkang hasil desain D{{ f(sd.D, 0) }}–{{ f(sd.s, 0) }} (diulang sampai stabil)._
{% endif %}
{%- endif %}
{%- set ad = r.at_design %}
{%- if ad %}

Tulangan transversal torsi $A_t$ pelat atas/bawah (mode {{ ad.mode }}, $q = A_t\/s$ = {{ f(ad.q, 4) }} mm²/mm, $s_"max"$ = {{ f(ad.s_max, 0) }} mm):\
#tab D{{ f(ad.D, 0) }}–{{ f(ad.s, 0) }}: $A_D\/s = {{ f(ad.A_bar / ad.s, 4) }} {{ ">=" if ad.ok else "<" }} {{ f(ad.q, 4) }}$ #u("mm²/mm") {{ okn(ad.ok) }}
{%- endif %}

#figure(image(bytes("{{ figs.rebar }}"), format: "svg", width: 100%), caption: [Sketsa penulangan hasil resume (potongan melintang berskala, posisi batang skematis dengan selimut $c_c$ = {{ f(i.cover, 0) }} mm; bukan gambar kerja).])
{%- if r.as_design %}

#tab _Mode desain: kebutuhan pelat sisi tarik pada resume memakai $A_(s,"perlu")$ = {{ f(r.as_design.A_s_req, 0) }} mm² hasil iterasi (sebelum pembulatan) ditambah porsi $A_ell$; pemeriksaan kapasitas memakai $A_(s,"terpasang")$ = {{ f(r.as_design.A_s_prov, 0) }} mm² (pembulatan $A_(s,"perlu")$ saja, tanpa porsi $A_ell$)._
{%- endif %}

== Rekapitulasi

#text(size: 9pt)[#table(
  columns: (1fr, auto, auto, auto, auto, auto),
  align: (left, center, right, right, right, center),
  table.header[*Pemeriksaan*][*Pasal*][*Kebutuhan*][*Kapasitas*][*Rasio*][*Status*],
{%- for c in r.checks %}
  [{{ c.name | replace("*", "\*") | replace("_", "\_") }} ({{ c.unit }})], [{{ c.clause }}], [{{ c.demand }}], [{{ c.capacity }}], [{{ f(c.ratio, 3) }}], [{% if c.status == "OK" %}#ok{% else %}#not-ok{% endif %}],
{%- endfor %}
)]

{% if r.status == "OK" -%}
*Penampang memenuhi seluruh pemeriksaan kekuatan.* #margin-note(ok)
{%- else -%}
*Penampang TIDAK memenuhi satu atau lebih pemeriksaan kekuatan.* #margin-note(not-ok)
{%- endif %}

_Batasan:_ box satu sel, web vertikal, tinggi konstan, lebar efektif flens sesuai input, _bonded tendon_. Periksa seluruh kombinasi Kuat dan penampang kritis; daerah-D (angkur, deviator, diafragma) didesain dengan _strut-and-tie_ (5.8).
