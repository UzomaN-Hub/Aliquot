"""Haematology: absolute white cell counts as calculated values (decision 047).

Revision ID: 0023
Revises: 0022
Created: 2026-12-09

A calculated parameter must name a known, tested formula (SCOPE.md); the database
keeps that list. Haematology adds the five absolute counts of the differential:
WBC times percentage / 100. Blood film, blood group and genotype need nothing new: they
are choice and text parameters, which the catalogue already has.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BEFORE = "'anion_gap', 'egfr_ckd_epi_2021', 'ldl_friedewald'"
_AFTER = (
    _BEFORE + ", 'abs_neutrophils', 'abs_lymphocytes', 'abs_monocytes', "
    "'abs_eosinophils', 'abs_basophils'"
)


def _check(names: str) -> str:
    return (
        "ALTER TABLE parameters DROP CONSTRAINT parameters_formula_check; "
        "ALTER TABLE parameters ADD CONSTRAINT parameters_formula_check "
        f"CHECK (formula IN ({names}))"
    )


def upgrade() -> None:
    op.execute(_check(_AFTER))


def downgrade() -> None:
    op.execute(_check(_BEFORE))
