{#- Lembar gambar batch box girder: A4 landscape, satu plot per lembar -#}
{#- Teks data sebagai string Typst agar karakter khusus (_, *, #, $) aman -#}
{%- macro t(x) -%}#"{{ (x | string) | replace('\\', '/') | replace('"', "'") }}"{%- endmacro -%}
#set page(paper: "a4", flipped: true, margin: 7mm)
#set text(font: ("Arial", "Liberation Sans", "DejaVu Sans"), size: 7.5pt, lang: "id")
#set par(leading: 0.45em, spacing: 0.6em)

#let ink = rgb("#1a1a1a")
#let red = rgb("#c00000")
#let lab(body) = text(size: 5.8pt, fill: luma(90), upper(body))
#let head(body) = block(above: 0pt, below: 1.6mm, text(size: 8pt, weight: "bold", upper(body)))
#let cell = (x, y) => if y == 0 { luma(225) } else { none }

{% for s in sheets %}
{% if not loop.first %}#pagebreak(){% endif %}
#block(width: 100%, height: 100%, stroke: 0.8pt + ink, inset: 0pt, breakable: false)[
  #grid(
    columns: (1fr, 92mm),
    rows: (100%,),
    // ── Kiri: plot ──
    grid.cell(stroke: (right: 0.6pt + ink), inset: 4mm)[
      #grid(
        rows: (auto, 1fr, auto),
        row-gutter: 2.5mm,
        align(center, text(size: 11pt, weight: "bold")[{{ t(s.title) }}]),
        align(center + horizon, image(bytes("{{ s.svg }}"), format: "svg",
          width: 100%, height: 100%, fit: "contain")),
        text(size: 6.5pt)[Satuan mm, kN, kN·m. AASHTO LRFD 2020. Tahanan: {{ t(basis_label) }}. {{ n_sections }} section, {{ n_runs }} perhitungan. Dibuat dengan kft-calc v{{ t(kft_version) }}.],
      )
    ],
    // ── Kanan: panel + kop ──
    grid.cell(inset: 0pt)[
      #grid(
        rows: (1fr, auto),
        block(inset: 3mm, width: 100%, height: 100%, clip: true)[
          #head[Daftar tidak OK]
          {%- if s.bad_rows %}
          #text(size: 6.2pt)[#table(
            columns: (auto, auto, 1fr, 1.25fr),
            stroke: 0.4pt + luma(140), inset: 1.6pt, fill: cell,
            table.header([*Sta*], [*Section*], [*Kombinasi*], [*Penyebab*]),
            {%- for r in s.bad_rows %}
            [{{ t(r.sta) }}], [{{ t(r.section) }}], [{{ t(r.load) }}], [#text(fill: red)[{{ t(r.status) }}]],
            {%- endfor %}
          )]
          {%- if s.more %}
          #text(size: 6.2pt)[+{{ s.more }} baris lagi (total {{ s.n_bad }}; rincian di Excel).]
          {%- endif %}
          {%- else %}
          #text(size: 7pt)[Semua OK pada plot ini.]
          {%- endif %}

          #v(2mm)
          #head[Pengaturan]
          #text(size: 6.2pt)[#table(
            columns: (auto, 1fr),
            stroke: 0.4pt + luma(140), inset: 1.6pt, fill: cell,
            table.header([*Parameter*], [*Nilai*]),
            {%- for r in settings %}
            [{{ t(r.Parameter) }}], [{{ t(r.Nilai) }}],
            {%- endfor %}
          )]

          #v(2mm)
          #head[Catatan]
          #text(size: 6.4pt)[
            {%- for n in s.notes %}
            - {{ t(n) }}
            {%- endfor %}
          ]
        ],
        // Kop gambar
        table(
          columns: (1fr, 1fr, 1fr, 1fr),
          stroke: 0.6pt + ink, inset: 1.8mm,
          table.cell(colspan: 4)[
            #lab[Proyek] \
            #text(size: 8.5pt, weight: "bold")[{{ t(project) }}] \
            #text(size: 7pt)[{{ t(client) }} — No. proyek {{ t(project_number) }}, pekerjaan {{ t(job) }}]
          ],
          table.cell(colspan: 4)[
            #text(size: 11pt, weight: "bold")[{{ t(s.title) }}] \
            #text(size: 7pt)[{{ t(s.subtitle) }}]
          ],
          table.cell(colspan: 4)[
            {%- if status_text | trim %}
            #lab[Status — Rev. {{ t(revision) }}, {{ t(version) }}] \
            #text(size: 10pt, weight: "bold", fill: red)[{{ t(status_text) }}]
            {%- else %}
            #lab[Revisi] \
            #text(weight: "bold")[Rev. {{ t(revision) }}, {{ t(version) }}]
            {%- endif %}
          ],
          [#lab[No. gambar] \ #text(weight: "bold")[{{ t(s.number) }}]],
          [#lab[Lembar] \ #text(weight: "bold")[{{ s.index }} / {{ n_sheets }}]],
          [#lab[Skala (A4)] \ tanpa skala],
          [#lab[Tanggal] \ #text(weight: "bold")[{{ t(date) }}]],
          [#lab[Dibuat] \ {{ t(engineer) }}],
          [#lab[Diperiksa] \ {{ t(checked_by) }}],
          [#lab[Disetujui] \ {{ t(reviewer) }}],
          align(center + horizon)[{% if logo_typ != "none" %}#image({{ logo_typ }}, width: 100%, height: 7mm, fit: "contain"){% else %}#lab[kft-calc]{% endif %}],
        ),
      )
    ],
  )
]
{% endfor %}
{% if not sheets %}
#align(center + horizon)[Tidak ada plot batch.]
{% endif %}
