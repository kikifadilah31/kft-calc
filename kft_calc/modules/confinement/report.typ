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
// CALCULATION SHEET — Confinement Pier Bundar
// Versi: 1.0
// Referensi: AASHTO LRFD Bridge Design Specifications
// ==========================================

= Analisis Tulangan Confinement Kolom Bundar

== Parameter Desain Input
#tab Kuat tekan beton, $f'_c$ = {{ fc }} #u("MPa") \
#tab Kuat leleh tulangan transversal, $f_"yh"$ = {{ fyh }} #u("MPa") \
#tab Diameter kolom, $D$ = {{ D }} #u("mm") \
#tab Selimut beton, $c$ = {{ cover }} #u("mm") \
#tab Diameter tulangan spiral, $d_"sp"$ = {{ d_sp }} #u("mm")

#figure(image(bytes("{{ fig_notation }}"), format: "svg", width: 100%), caption: [Notasi penampang: diameter kolom $D$, selimut ke sisi luar spiral, diameter inti $d_c = D - 2 c$, spiral $d_"sp"$, dan spasi spiral $s$ (hasil hitungan).])

#v(1em)
== Properti Penampang Kolom
Luas penampang kotor kolom:\
#tab $A_g = (pi D^2)/4$ \
#tab $A_g = (pi ({{ D }})^2)/4 = {{ Ag_fmt }} #u("mm²")$

Diameter inti kolom:\
#custom-eq("[AASHTO Art. 5.11.4.1.4]", $d_c = D - 2 c$) \
#tab $d_c = {{ D }} - 2({{ cover }}) = {{ dc }} #u("mm")$

Luas inti kolom:\
#tab $A_c = (pi d_c^2)/4$ \
#tab $A_c = (pi ({{ dc }})^2)/4 = {{ Ac_fmt }} #u("mm²")$

#v(1em)
== Rasio Volumetrik Tulangan Confinement Minimum
Syarat confinement pada zona sendi plastis:\
#custom-eq("[AASHTO Eq. 5.11.4.1.4-1]", $rho_"s1" = 0.12 f'_c / f_"yh"$) \
#tab $rho_"s1" = 0.12 times {{ fc }} / {{ fyh }} = {{ rho_s1 }}$

Syarat umum kolom dengan tulangan spiral:\
#custom-eq("[AASHTO Eq. 5.6.4.6-1]", $rho_"s2" = 0.45 (A_g / A_c - 1) f'_c / f_"yh"$) \
#tab $rho_"s2" = 0.45 times ({{ Ag_fmt }} / {{ Ac_fmt }} - 1) times {{ fc }} / {{ fyh }} = {{ rho_s2 }}$

Rasio volumetrik minimum penentu (maksimum):\
#tab $rho_"s, req" = max(rho_"s1", rho_"s2")$ \
#tab $rho_"s, req" = "max"({{ rho_s1 }}, {{ rho_s2 }}) = {{ rho_s_req }}$

#v(1em)
== Batas Spasi Maksimum Transversal
Batas maksimum berdasarkan seperempat dimensi komponen terkecil:\
#custom-eq("[AASHTO Art. 5.11.4.1.5]", $s_"max1" = D / 4$) \
#tab $s_"max1" = {{ D }} / 4 = {{ s_max1 }} #u("mm")$

Batas maksimum absolut ($4.0 #u("in")$):\
#custom-eq("[AASHTO Art. 5.11.4.1.5]", $s_"max2" = 100 #u("mm")$)

Batas spasi maksimum aktual yang diizinkan:\
#tab $s_"max" = min(s_"max1", s_"max2")$ \
#tab $s_"max" = "min"({{ s_max1 }}, {{ s_max2 }}) = {{ s_max }} #u("mm")$

#v(1em)
== Evaluasi dan Kesimpulan Spasi Tulangan Aktual
Luas penampang satu kaki tulangan spiral:\
#tab $A_"sp" = (pi d_"sp"^2) / 4$ \
#tab $A_"sp" = (pi ({{ d_sp }})^2) / 4 = {{ Asp }} #u("mm²")$

Kebutuhan spasi berdasarkan rasio volumetrik:\
#tab $s_"req" = (4 A_"sp") / (d_c rho_"s, req")$ \
#tab $s_"req" = (4 times {{ Asp }}) / ({{ dc }} times {{ rho_s_req }}) = {{ s_req }} #u("mm")$

Spasi desain akhir yang digunakan (memenuhi semua batas maksimum):\
#tab $s_"design" = min(s_"req", s_"max")$ \
#tab $s_"design" = "min"({{ s_req }}, {{ s_max }}) = {{ s_design }} #u("mm")$

#v(1em)
{%- if status == "OK" %}
#tab $s_"design" >= 25 #u("mm")$ #margin-note(ok) \
#tab *Spasi memenuhi syarat kemudahan pelaksanaan.*
{%- else %}
#tab $s_"design" < 25 #u("mm")$ #margin-note(not-ok) \
#tab *Spasi terlalu rapat. Berisiko terjadi keropos/honeycomb.*
{%- endif %}
