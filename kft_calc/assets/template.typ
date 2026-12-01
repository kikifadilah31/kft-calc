// ============================================================
// CALCULATION SHEET TEMPLATE
// Versi 2.0 — Fully Dynamic & Configurable
// ============================================================

// --- UTILITY FUNCTIONS ---
// Indentasi standar untuk baris perhitungan
#let tab = h(2em)

// Margin note: menempatkan konten di kolom margin kanan
#let margin-note(content) = place(
  left, dx: 154mm,
  block(width: 33mm, text(size: 10pt)[#content]),
)

// Pewarnaan satuan (default: biru)
#let u(satuan, color: rgb("0055cc")) = text(fill: color)[#satuan]

// Status pengecekan dengan warna
#let ok = text(fill: rgb("008000"))[*OK*]
#let not-ok = text(fill: red)[*NOT OK*]

// Persamaan dengan tag referensi rata kanan
#let custom-eq(tag, eq) = box(width: 100%, grid(
  columns: (1fr, auto),
  align: (left + horizon, right + horizon),
  [#tab#eq], text(size: 10pt, tag),
))

// --- MAIN TEMPLATE FUNCTION ---
#let calc-sheet(
  // ── Header Information ──
  client: "Client Name",
  project: "Project Name",
  project-number: "ABCD1234",
  job: "0001",
  date: "27/11/2012",
  version: "Design-1A-RC-001",
  engineer: "KFT",
  checked-by: "AD",
  reviewer: "AD",
  logo: none,  // nama file logo di folder assets, atau none

  // ── Typography ──
  font-family: "New Computer Modern",
  font-size: 12pt,
  v-spacing: 1.3em,     // Jarak antar paragraf (baris kosong)
  line-spacing: 1.3em,  // Jarak antar baris (menggunakan \)

  // ── Theme Colors ──
  content-bg: rgb("e6f2ff"),   // Warna latar area konten & margin note
  header-bg: rgb("f2f2f2"),    // Warna latar header
  border-width: 0.5mm,         // Ketebalan garis border

  body,
) = {
  // ── 1. Typography Setup ──
  set text(size: font-size, font: font-family)
  set par(
    spacing: v-spacing,
    leading: line-spacing,
    justify: true,
    first-line-indent: 0cm,
  )
  set heading(numbering: "1.1")

  // ── 2. Background & Header Structure ──
  let bg-structure = context {
    // Box Konten Utama
    place(top + left, dx: 10mm, dy: 45mm,
      rect(width: 155mm, height: 242mm, fill: content-bg, stroke: border-width))

    // Box Margin Note
    place(top + left, dx: 165mm, dy: 45mm,
      rect(width: 37mm, height: 242mm, fill: content-bg, stroke: border-width))

    // Box Header
    place(top + left, dx: 10mm, dy: 10mm, block(
      width: 192mm,
      height: 30mm,
      fill: header-bg,
      stroke: border-width,
      inset: (x: 4pt, y: 2pt),
      align(horizon)[
        #grid(
          columns: (1fr, 65mm),
          align: (left + horizon, right + horizon),
          text(size: 10pt)[
            #table(
              columns: (auto, 1fr, auto, 1fr),
              align: (left + horizon, right + horizon, left + horizon, right + horizon),
              stroke: (x, y) => (
                left: if x == 2 { 0.5pt } else { 0pt },
                top: 0pt, bottom: 0pt, right: 0pt,
              ),
              inset: 3pt,
              [*Client*], [#client], [*Page*], [#counter(page).display() / #counter(page).final().at(0)],
              [*Project*], [#project], [*Date*], [#date],
              [*Project No*], [#project-number], [*Version*], [#version],
              [*Job*], [#job], [*Engineer*], [#engineer],
              [*Checked By*], [#checked-by], [*Reviewer*], [#reviewer],
            )
          ],
          align(center + horizon)[
            #if logo != none and type(logo) == str {
              image(logo, width: 90%, fit: "contain")
            } else {
              []
            }
          ],
        )
      ],
    ))
  }

  // ── 3. Page Setup ──
  set page(
    paper: "a4",
    margin: (left: 13mm, right: 46mm, top: 48mm, bottom: 40mm),
    background: bg-structure,
  )

  body
}
