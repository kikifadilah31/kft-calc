{#- Laporan ringkasan batch desain tulangan box girder -#}
{%- macro f(x, d=1) -%}{{ ("%." ~ d ~ "f") | format(x) }}{%- endmacro -%}
{#- Teks data sebagai string Typst agar karakter khusus (_, *, #, $) aman -#}
{%- macro t(x) -%}#"{{ (x | string) | replace('\\', '/') | replace('"', "'") }}"{%- endmacro -%}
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
  font-size: 10pt,
  line-spacing: 0.9em,
  v-spacing: 0.9em,
)

#set table(stroke: 0.5pt + luma(150), inset: 3pt)

= Batch Desain Tulangan Box Girder

Desain tulangan seluruh section (I dan J) sepanjang stationing untuk semua kombinasi beban (AASHTO LRFD 2020; lentur, geser, torsi; mode desain $A_s$). Untuk setiap bagian tulangan diambil *envelope*: kebutuhan terbesar di antara semua kombinasi pada section tersebut. Mode penulangan: *{{ mode }}*.

#tab Jumlah section: {{ n_sections }} \
#tab Jumlah kombinasi: {{ n_loads }} \
#tab Jumlah perhitungan (section × kombinasi): {{ n_runs }} \
#tab Perhitungan berstatus tidak OK: {{ n_bad }}

== Pengaturan

#text(size: 9pt)[#table(
  columns: (auto, 1fr),
  table.header[*Parameter*][*Nilai*],
{%- for row in settings %}
  [{{ t(row.Parameter) }}], [{{ t(row.Nilai) }}],
{%- endfor %}
)]

== Ringkasan per Bagian (maksimum seluruh stationing)

#text(size: 9pt)[#table(
  columns: (1fr, auto, auto, auto, auto, auto, auto),
  align: (left, center, right, right, center, left, right),
  table.header[*Bagian*][*Penulangan*][*Perlu (mm²)*][*Station*][*Section*][*Kombinasi*][*Tidak OK*],
{%- for r in summary %}
  [{{ t(r.bagian) }}], [{{ t(r.bars) }}], [{{ f(r.A_req, 0) }}{% if r.trans %}#super[a]{% endif %}], [{{ f(r.station, 1) }}], [{{ t(r.elem ~ " " ~ r.part) }}], [{{ t(r.load) }}], [{{ r.n_bad }}],
{%- endfor %}
)]

#text(size: 8.5pt)[#super[a] Tulangan transversal (sengkang, $A_t$): luas satu batang pada spasi hasil. "Tidak OK" = jumlah section × kombinasi pada bagian tersebut yang tidak terpenuhi (mis. D32 tidak cukup, spasi minimum).]

== Diagram Kebutuhan dan Penulangan per Bagian

Garis biru tua: kebutuhan envelope per station (maksimum section I/J); garis merah: luas terpasang; lingkaran ungu: status tidak OK (silang hitam: luas terpasang); panel bawah: {% if mode_key == "spacing" %}diameter{% else %}spasi{% endif %} hasil. Titik kosong abu-abu: tulangan bagian tersebut *tidak perlu* di station itu — untuk $A_ell$ web dan $A_t$ pelat karena torsi diabaikan ($T_u <= 0.25 phi T_"cr"$) pada semua kombinasi. Tulangan minimum susut dan suhu (5.10.6) tidak dihitung oleh program ini dan tetap harus dipasang.

{% for zone, svg in figs.items() %}
#figure(image(bytes("{{ svg }}"), format: "svg", width: 100%), caption: [{{ t(zone_labels[zone]) }}])
{% endfor %}

{% if spag_zone %}
== Spaghetti Kebutuhan Tulangan per Bagian

Garis tipis: kebutuhan tiap kombinasi beban (biru; oranye = kombinasi berawalan E / gempa), maksimum section I/J di station yang sama; station tanpa kebutuhan bernilai nol. Garis merah tegas: tulangan terpasang (envelope); garis biru tua: envelope kebutuhan; lingkaran ungu / silang hitam: kebutuhan / terpasang dengan status tidak OK. Tulangan transversal (sengkang, $A_t$) diplot sebagai $A\/s$ per batang (mm²/mm) agar kombinasi dengan spasi berbeda sebanding. Label: $n$D–s untuk sengkang ($n$ kaki per web), 2D–s untuk bundle 2 batang.

{% for zone, svg in spag_zone.items() %}
#figure(image(bytes("{{ svg }}"), format: "svg", width: 100%), caption: [Spaghetti: {{ t(zone_labels[zone]) }}])
{% endfor %}
{% endif %}

{% if cap_figs %}
== Gaya Terfaktor dan Tahanan Terfaktor

Tahanan dihitung dengan {{ cap_basis }}. Di tiap station digambar kombinasi penentu (rasio gaya/tahanan terbesar di antara section I/J dan semua kombinasi), sehingga gaya dan tahanannya berasal dari kombinasi yang sama. Untuk momen, kombinasi penentu dicari terpisah untuk momen positif dan negatif (dua garis; sumbu dibalik, momen negatif di atas) karena satu station bisa memuat keduanya dari kombinasi berbeda. $phi V_n$ untuk seluruh box ($n$ × per web pada prosedur umum). $phi T_n = phi 2 A_o (A_t\/s) f_y cot theta lambda_"duct"$ (5.7.3.6.2-1; segmental 5.12.5.3.8d-2 dengan $theta$ = 45°) memakai $A_t\/s$ = kaki sengkang terpasang dikurangi kebutuhan geser per kaki, dibatasi $A_t$ pelat atas/bawah; bila $T_u <= 0.25 phi T_"cr"$ torsi boleh diabaikan (5.7.2.1) dan titik tidak ditandai.

{% for k, svg in cap_figs.items() %}
#figure(image(bytes("{{ svg }}"), format: "svg", width: 100%), caption: [{{ {"M": "Momen", "V": "Geser", "T": "Torsi"}[k] }}: gaya terfaktor vs tahanan terfaktor])
{% endfor %}

{% if ratio_cap %}
=== Rasio Gaya terhadap Tahanan Terfaktor

Setiap kombinasi beban dibagi tahanan terfaktornya sendiri ({{ cap_basis }}); garis tipis biru per kombinasi, garis biru tua rasio maksimum, garis merah batas 1,0. Lingkaran ungu: run dengan rasio $> 1$; lingkaran kosong: di atas batas sumbu (termasuk tahanan nol). Torsi dengan $T_u <= 0.25 phi T_"cr"$ boleh diabaikan dan diberi rasio 0. Rasio hanya membandingkan gaya dengan tahanan; pemeriksaan lain (tulangan longitudinal, tulangan minimum, detail) tidak tercakup.

{% for k, svg in ratio_cap.items() %}
#figure(image(bytes("{{ svg }}"), format: "svg", width: 100%), caption: [Rasio {{ {"M": "momen", "V": "geser", "T": "torsi"}[k] }}])
{% endfor %}
{% endif %}

{% if spag_cap %}
=== Spaghetti Gaya Terfaktor

Garis tipis biru: gaya terfaktor setiap kombinasi beban sepanjang station ($M_u$ bertanda, sumbu momen dibalik: momen negatif di atas; $|V_u|$, $|T_u|$). Garis merah tegas / putus-putus: tahanan terfaktor maksimum / minimum antar kombinasi; garis hitam: tahanan kombinasi penentu (rasio terbesar) dengan {{ cap_basis }}; untuk momen digambar terpisah untuk momen positif dan negatif, terputus di station tanpa momen bertanda tersebut. Tahanan berbeda antar kombinasi walau tulangannya sama ($phi M_n$ bergantung $N_u$; $phi T_n$ memakai sisa kapasitas kaki sengkang setelah geser kombinasi tersebut; pada basis desain tulangan tiap kombinasi juga berbeda), sehingga garis tipis di atas garis hitam belum tentu gagal. Lingkaran ungu: setiap run dengan gaya melampaui tahanan kombinasinya sendiri; silang hitam: tahanan kombinasi tersebut. Torsi: garis hijau titik-titik $0.25 phi T_"cr"$.

{% for k, svg in spag_cap.items() %}
#figure(image(bytes("{{ svg }}"), format: "svg", width: 100%), caption: [Spaghetti {{ {"M": "momen", "V": "geser", "T": "torsi"}[k] }}])
{% endfor %}
{% endif %}
{% endif %}

== Envelope Penulangan per Section

#text(size: 7pt)[#table(
  columns: (auto, auto, auto{% for z in zones %}, 1fr{% endfor %}),
  align: center,
  table.header[*Sta*][*Elem*][*Part*]{% for z in zones %}[*{{ t(z) }}*]{% endfor %},
{%- for r in rows %}
  [{{ f(r.station, 1) }}], [{{ r.elem }}], [{{ t(r.part) }}]{% for z in zones %}, [{{ t(r[z]) }}]{% endfor %},
{%- endfor %}
)]

{% if bad %}
== Section dengan Perhitungan Tidak OK

#text(size: 8.5pt)[#table(
  columns: (auto, auto, auto, auto),
  table.header[*Station*][*Elem*][*Part*][*Jumlah kombinasi tidak OK*],
{%- for r in bad %}
  [{{ f(r.station, 1) }}], [{{ r.elem }}], [{{ t(r.part) }}], [{{ r.n }}],
{%- endfor %}
)]
{% endif %}

{% if warnings or errors %}
== Catatan

{% for w in warnings %}
- {{ t(w) }}
{% endfor %}
{% for e in errors %}
- Error: {{ t(e) }}
{% endfor %}
{% endif %}
