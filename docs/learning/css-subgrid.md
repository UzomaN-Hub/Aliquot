# CSS subgrid: fields that line up

**The problem.** Two fields side by side, each a little stack: label, maybe a hint, the box, maybe an error. If only one has a hint, its box is pushed down and the neighbour's box looks raised. Each stack is laid out on its own, so neither knows how tall the other's label area is.

**What a grid does.** `display: grid` lays children out in rows and columns. The *children* line up, but the *insides* of each child don't: each child is still its own little stack.

**What subgrid adds.** `grid-template-rows: subgrid` lets a child use its parent's rows for its own insides. In a `FieldRow`:
- the row is a grid with two (or three) columns;
- each `Field` spans **three** of the row's grid rows (`row-span-3`) and lays out its label-and-hint · control · error on *those shared rows* (`grid-rows-subgrid`).

So the label rows of both fields become one row, as tall as the taller label-and-hint, and both boxes start on the same line. An error under one field grows the shared third row; it never moves a box.

**What goes wrong without it:** boxes at different heights in any row where one field has a hint, a long label or an error. It looks unfinished and makes forms harder to scan.

**Where it's used in Aliquot**
- `apps/web/src/components/ui/field.tsx`: `FieldRow` and `fieldRowClasses`.
- Every side-by-side row of fields (decision 071).
- `apps/web/e2e/forms-alignment.spec.ts`: measures every form and fails if two controls on one line start more than 1 px apart.
- `/styleguide` → "Page section and field rows".

Browser support: every current browser (Chrome and Edge 117+, Firefox 71+, Safari 16+).
