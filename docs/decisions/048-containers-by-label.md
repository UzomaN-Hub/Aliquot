# 048: Containers are named by what they contain, not cap colour

**Date:** 2026-12-09 · **Status:** Accepted

## Context
The default specimens named their tubes with cap colours ("EDTA tube (purple top)"). Uzoma (medical lab scientist) pointed out that colour doesn't define a container. Some EDTA tubes have green caps, and so do some lithium heparin tubes; colours differ between makers and labs. Staff must read the tube's label. A colour in our defaults could send someone to the wrong tube.

## Decision
- **The default containers say what they are:** "Plain or serum-separator (gel) tube", "Fluoride oxalate tube", "EDTA tube". A test refuses any colour word in a default container.
- **Each lab names its own specimens and containers.** The Manager renames them in Catalogue → Specimens and containers (e.g. "K2 EDTA tube, 4 mL"). The change is audited with before/after and idempotent. New labels print the new name; samples already collected keep theirs.
- The "add a test" form now hints "What the tube contains, e.g. EDTA tube (not the cap colour)".

## Alternatives considered
- **Keep colours as a helpful hint:** it helps only when every supplier agrees, and it misleads exactly when they don't. Wrong-tube collections are a common pre-analytical error.
- **A data migration to rewrite labs' existing container names:** they're the labs' own data now. Labs that copied the old defaults can rename them in one click, and the demo seed does so for Tavnit.

## Consequences
- Labs that loaded defaults before this change still show the old wording until their Manager renames it.
