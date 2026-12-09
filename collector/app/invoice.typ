// An invoice (plan.md M40), laid out from what app/invoice_pdf.py hands it as JSON in
// `sys.inputs.invoice`: every text already formatted (Dutch dates, euro amounts), so this
// file only places it. Text from the data is inserted as text, never run as markup.
//
// The look follows the sender's own site on white paper: Inter with JetBrains Mono for the
// labels, navy ink, and its mint-to-violet gradient where mint stays visible (a bar along
// the top, the rule over the total). Until those fonts are in app/fonts, Instrument Sans.

#let d = json(bytes(sys.inputs.invoice))
#let navy = rgb("#0a192f")
#let muted = rgb("#4a5572")
#let rule = rgb("#d9dee9")
#let mint = rgb("#64ffda")
#let violet = rgb("#7c5cff")
#let brand = gradient.linear(mint, violet)
#let sans = ("Inter 18pt", "Inter", "Instrument Sans")  // Google's static Inter: "Inter 18pt"
#let mono = ("JetBrains Mono", "Instrument Sans")

#set document(title: d.title, author: d.sender.name)
#set page(paper: "a4", margin: (x: 2.2cm, top: 2.4cm, bottom: 2.6cm),
  background: place(top, rect(width: 100%, height: 5pt, fill: brand)),
  footer: context [
    #set text(font: mono, size: 7.5pt, fill: muted)
    #d.sender.name
    #if d.sender.email != "" [ #h(0.4em) · #h(0.4em) #d.sender.email ]
    #h(1fr) #d.title
  ])
#set text(font: sans, size: 10pt, fill: navy, lang: "nl", number-width: "tabular")
#set par(leading: 0.6em)

#let label(body) = text(font: mono, size: 7.5pt, fill: muted)[
  #text(fill: violet, ">") #body]
#let lines(items) = items.join(linebreak())
#let mark(initials) = box(fill: navy, stroke: 1pt + mint, radius: 4pt,
  inset: (x: 0.55em, y: 0.5em),
  text(font: mono, size: 12pt, weight: "bold", fill: mint, initials))

// Header: who sends, and what this is.
#grid(columns: (auto, 1fr, auto), column-gutter: 0.9em, align: (left + top, left + top,
  right + top),
  if d.initials != "" { mark(d.initials) },
  [
    #text(size: 12pt, weight: "bold", d.sender.name) \
    #text(fill: muted, lines(d.sender.address))
    #if d.sender.email != "" [ \ #text(fill: muted, d.sender.email) ]
  ],
  [
    #text(size: 28pt, weight: "bold", tracking: -0.02em, "Factuur") \
    #v(-0.2em)
    #text(font: mono, size: 10pt, fill: violet, d.number)
  ],
)

#v(1.5cm)

// Who pays, and the dates.
#grid(columns: (1fr, auto), column-gutter: 1cm, align: top,
  [
    #label[Aan] \
    #v(0.15em)
    #text(weight: "bold", d.client.name) \
    #lines(d.client.address)
    #if d.client.reference != "" [ \ #d.client.reference ]
  ],
  grid(columns: (auto, auto), column-gutter: 1.2em, row-gutter: 0.8em, align: horizon,
    label[Factuurnummer], d.number,
    label[Factuurdatum], d.issued,
    label[Periode], d.period,
    label[Vervaldatum], d.due,
  ),
)

#v(1.4cm)

// The lines: costs passed on at cost price, then the fee, then the total.
#let amount(body) = align(right, body)
#let heading-row(body) = table.cell(colspan: 2, inset: (top: 1.1em, bottom: 0.5em),
  text(weight: "bold", body))

#table(
  columns: (1fr, auto), stroke: none, inset: (x: 0pt, y: 0.45em),
  table.header(label[Omschrijving], amount(label[Bedrag])),
  table.hline(stroke: 0.6pt + rule),
  ..if d.costs.len() > 0 {
    (heading-row[Doorbelaste kosten (tegen kostprijs)],)
    d.costs.map(c => (c.description, amount(c.amount))).flatten()
    (table.hline(stroke: 0.4pt + rule),
     text(fill: muted, "Subtotaal doorbelaste kosten"), amount(text(fill: muted, d.costs_total)))
  },
  heading-row[Vergoeding],
  d.fee.description, amount(d.fee.amount),
  table.cell(colspan: 2, inset: (top: 0.9em, bottom: 0pt), []),
  table.cell(colspan: 2, inset: 0pt, rect(width: 100%, height: 1.5pt, fill: brand)),
  table.cell(inset: (top: 0.7em), text(size: 12pt, weight: "bold", "Totaal")),
  table.cell(inset: (top: 0.7em), amount(text(size: 12pt, weight: "bold", d.total))),
)

#v(0.3em)
#text(fill: muted, "Geen btw in rekening gebracht.")

#v(1.2cm)

// How to pay.
#block(width: 100%, inset: (left: 0.9em, y: 0.2em), stroke: (left: 2pt + violet))[
  #label[Betaling] \
  #v(0.15em)
  Graag binnen #d.term_days dagen overmaken op #text(weight: "bold", d.iban)
  t.n.v. #d.sender.name, onder vermelding van factuurnummer #d.number.
]
