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
)

// ==========================================
// CALCULATION SHEET — Punching Shear Pilecap
// Versi: 1.0
// Referensi: AASHTO LRFD 2020
// ==========================================

= Analisis Kapasitas Punching Shear Pilecap

== Parameter Desain Input
#tab Beban aksial terfaktor (pile), $P_u$ = {{ P_u }} #u("kN") \
#tab Kuat tekan beton, $f'_c$ = {{ fc }} #u("MPa") \
#tab Diameter tiang, $D$ = {{ D }} #u("mm") \
#tab Tebal pilecap, $t$ = {{ t }} #u("mm") \
#tab Selimut beton, $"cover"$ = {{ cover }} #u("mm") \
#tab Jarak tepi pile ke tepi pilecap arah 1, $a_1$ = {{ a_1 }} #u("mm") \
#tab Jarak tepi pile ke tepi pilecap arah 2, $a_2$ = {{ a_2 }} #u("mm") \
#tab Posisi tiang: *{{ pile_position }}*

#figure(image(bytes("{{ fig_notation }}"), format: "svg", width: 100%), caption: [Notasi geometri: denah tiang dengan persegi ekuivalen $c_1 = c_2 = sqrt(A)$, jarak $a_1$, $a_2$ ke muka persegi, penampang kritis sejarak $d_v slash 2$ (garis putus), dan potongan tebal pilecap (berskala dari input).])

#v(1em)
== Properti Geometri Tiang
Luas penampang tiang:\
#tab $A = (pi D^2)/4$ \
#tab $A = (pi ({{ D }})^2)/4 = {{ A_fmt }} #u("mm²")$

Lebar ekivalen tiang (konversi lingkaran ke persegi):\
#tab $c_1 = sqrt(A) = {{ c_1 }} #u("mm")$ \
#tab $c_2 = sqrt(A) = {{ c_2 }} #u("mm")$

#v(1em)
== Effective Depth Pilecap
#tab $d_v = t - "cover"$ \
#tab $d_v = {{ t }} - {{ cover }} = {{ d_v }} #u("mm")$

#v(1em)
== Panjang Penampang Kritis (Critical Section)

{%- if b_o_is_override %}
#tab *Override manual:* \
#tab $b_o = {{ b_o }} #u("mm")$ _(nilai ditentukan oleh user)_
{%- elif pile_position == "corner" %}
Posisi tiang: *Corner* (tiang ujung — dua sisi terbuka):\
#tab $b_o = a_1 + c_1 + d_v + a_2 + c_2$ \
#tab $b_o = {{ a_1_fmt }} + {{ c_1 }} + {{ d_v }} + {{ a_2_fmt }} + {{ c_2 }} = {{ b_o }} #u("mm")$
{%- elif pile_position == "edge" %}
Posisi tiang: *Edge* (tiang tepi — satu sisi terbuka):\
#tab $b_o = 2 a_1 + 2 c_1 + 2 d_v + c_2$ \
#tab $b_o = 2({{ a_1_fmt }}) + 2({{ c_1 }}) + 2({{ d_v }}) + {{ c_2 }} = {{ b_o }} #u("mm")$
{%- else %}
Posisi tiang: *Inner* (tiang dalam — full perimeter):\
#tab $b_o = 2(c_1 + d_v) + 2(c_2 + d_v)$ \
#tab $b_o = 2({{ c_1 }} + {{ d_v }}) + 2({{ c_2 }} + {{ d_v }}) = {{ b_o }} #u("mm")$
{%- endif %}

#v(1em)
== Perhitungan Kapasitas Punching Shear

Shear reduction factor:\
#tab $phi.alt_V = 0.75$

Rasio sisi panjang/pendek tiang:\
#tab $beta_c = max(c_1, c_2) / min(c_1, c_2)$ \
#tab $beta_c = {{ beta_c }}$

Nominal Punching Shear Capacity 1:\
#custom-eq("[AASHTO 2020, Eq. 5.12.8.6.3-1]", $V_(n 1) = (0.17 + 0.33 / beta_c) dot sqrt(f'_c) dot b_o dot d_v$) \
#tab $V_(n 1) = (0.17 + 0.33 / {{ beta_c }}) times sqrt({{ fc }}) times {{ b_o }} times {{ d_v }}$ \
#tab $V_(n 1) = {{ V_n1 }} #u("kN")$

Max Nominal Punching Shear Capacity:\
#custom-eq("[AASHTO 2020, Eq. 5.12.8.6.3-1]", $V_(n, max) = 0.33 dot sqrt(f'_c) dot b_o dot d_v$) \
#tab $V_(n, max) = 0.33 times sqrt({{ fc }}) times {{ b_o }} times {{ d_v }}$ \
#tab $V_(n, max) = {{ V_n_max }} #u("kN")$

Governing Nominal Capacity:\
#tab $V_n = min(V_(n 1), V_(n, max))$ \
#tab $V_n = "min"({{ V_n1 }}, {{ V_n_max }}) = {{ V_n }} #u("kN")$

Punching Shear Capacity:\
#tab $V_r = phi.alt_V times V_n$ \
#tab $V_r = 0.75 times {{ V_n }} = {{ V_r }} #u("kN")$

#v(1em)
== Evaluasi dan Kesimpulan

Rasio utilisasi:\
#tab $"UR" = P_u / V_r = {{ P_u }} / {{ V_r }} = {{ utilization_ratio }}$

#v(1em)
{%- if status == "OK" %}
#tab $V_r = {{ V_r }} #u("kN") >= P_u = {{ P_u }} #u("kN")$ #margin-note(ok) \
#tab *Kapasitas punching shear memenuhi syarat.*
{%- else %}
#tab $V_r = {{ V_r }} #u("kN") < P_u = {{ P_u }} #u("kN")$ #margin-note(not-ok) \
#tab *Kapasitas punching shear TIDAK memenuhi syarat.*
{%- endif %}
