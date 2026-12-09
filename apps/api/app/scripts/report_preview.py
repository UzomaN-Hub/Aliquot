"""Make a sample result report from fictional data, without a database (decision 041).

Used to look at the PDF design. The PDF engine needs Linux libraries, so on Windows run
it inside the API image (from apps/api):

    docker build -t aliquot-api .
    docker run --rm -v ${PWD}/.storage:/out aliquot-api `
      python -m app.scripts.report_preview /out/preview.pdf [--amended]

Everything here is made up: the patient, the lab and the staff.
"""

import sys
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.core.enums import Section
from app.modules.delivery import pdf
from app.modules.delivery.models import ReportKind
from app.modules.delivery.service import report_context
from app.modules.requests.service import ReportRequest
from app.modules.results.schemas import (
    CurrentValue,
    EntrySheet,
    RangeShown,
    SheetParameter,
    SheetPatient,
    SheetTest,
)
from app.modules.tenants.service import Letterhead

NOW = datetime(2026, 12, 6, 13, 5, tzinfo=UTC)


def _p(
    code: str,
    name: str,
    unit: str,
    value: str,
    flag: str | None,
    low: float | None,
    high: float | None,
    *,
    formula: str | None = None,
    was: str | None = None,
    reason: str | None = None,
) -> SheetParameter:
    return SheetParameter(
        id=uuid4(),
        code=code,
        name=name,
        unit=unit,
        decimals=1,
        value_type="numeric",
        choices=None,
        formula=formula,
        range=RangeShown(low=low, high=high, critical_low=None, critical_high=None),
        range_note=None,
        current=CurrentValue(
            value=value,
            flag=flag,
            version=2 if was else 1,
            entered_at=NOW,
            amend_reason=reason,
            was=was,
        ),
        calc_note=None,
    )


def sample_sheet(amended: bool) -> EntrySheet:
    reason = "Haemolysed sample; re-run on a fresh collection" if amended else None
    potassium = (
        _p("K", "Potassium", "mmol/L", "4.3", "N", 3.5, 5.1, was="6.5", reason=reason)
        if amended
        else _p("K", "Potassium", "mmol/L", "6.5", "CH", 3.5, 5.1)
    )
    eucr = SheetTest(
        id=uuid4(),
        code="EUCR",
        name="Electrolytes, urea and creatinine",
        status="amended" if amended else "released",
        parameters=[
            _p("NA", "Sodium", "mmol/L", "140", "N", 135, 145),
            potassium,
            _p("CL", "Chloride", "mmol/L", "104", "N", 98, 107),
            _p("HCO3", "Bicarbonate", "mmol/L", "24", "N", 22, 29),
            _p("UREA", "Urea", "mmol/L", "5.0", "N", 2.5, 7.8),
            _p("CREA", "Creatinine", "µmol/L", "88", "N", 64, 104),
            _p("AG", "Anion gap", "mmol/L", "12", "N", 8, 16, formula="anion_gap"),
            _p(
                "EGFR",
                "eGFR (CKD-EPI 2021)",
                "mL/min/1.73m²",
                "87",
                "L",
                90,
                None,
                formula="egfr_ckd_epi_2021",
            ),
        ],
    )
    return EntrySheet(
        sample_id=uuid4(),
        barcode="261206-0001-CP1",
        section=Section.CHEM_PATH,
        status="released",
        is_stat=True,
        lab_no="261206-0001",
        clinical_details="Generalised weakness for 3 days; on lisinopril.",
        received_at=NOW - timedelta(hours=2),
        due_at=None,
        patient=SheetPatient(
            name="OKONKWO, Emeka Chukwudi",
            sex="M",
            date_of_birth=date(1966, 3, 10),
            dob_estimated=False,
            age_days=22_186,
            age_years=60,
        ),
        tests=[eucr],
        can_edit=False,
        can_verify=False,
        can_amend=False,
        amended=amended,
        entered_by=["Chidinma Eze"],
        entered_at=NOW - timedelta(hours=1),
        sent_back=None,
        amended_by="Tunde Bakare" if amended else None,
        amended_at=NOW + timedelta(hours=2) if amended else None,
        verified_by="Tunde Bakare",
        released_at=NOW,
    )


def main() -> None:
    out = sys.argv[1] if len(sys.argv) > 1 else "preview.pdf"
    amended = "--amended" in sys.argv
    lab = Letterhead(
        name="Tavnit Labs",
        legal_name="Tavnit Diagnostics Ltd",
        address="12 Example Crescent, Ikeja, Lagos",
        phone="+234 800 000 0000",
        email="results@tavnit.example",
        logo_key=None,
        timezone=ZoneInfo("Africa/Lagos"),
        active=True,
        link_expiry_hours=48,
        signatories=(
            ("Dr Funmi Bello", "Consultant Chemical Pathologist"),
            ("Kunle Ade", "Laboratory Director"),
        ),
    )
    context = report_context(
        sheet=sample_sheet(amended),
        lab=lab,
        logo=None,
        request=ReportRequest(
            lab_no="261206-0001",
            patient_id=uuid4(),
            doctor_name="Dr Ngozi Adeyemi",
            doctor_facility="Example General Hospital",
            clinical_details="Generalised weakness for 3 days; on lisinopril.",
        ),
        hospital_no="EGH-004512",
        specimen="Serum",
        collected_at=NOW - timedelta(hours=3),
        kind=ReportKind.AMENDED if amended else ReportKind.FINAL,
        version=2 if amended else 1,
        now=NOW,
        platform_name="Aliquot",
    )
    with open(out, "wb") as file:
        file.write(pdf.html_to_pdf(pdf.render_html(context)))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
