"""Fill a lab with fictional demo data for a full test (testing checkpoint, decision 049).

    Local:    uv run python -m app.scripts.demo_seed
    Staging:  uv run python -m app.scripts.demo_seed --staging --lab tavnit

On staging it asks for the database owner URL (hidden, like create_platform_admin) and
runs on your own computer, never in CI. The lab must exist and be active: reactivate
it in the console first.

What it does, through the app's own services (so the data is exactly what the app
would make):
- turns on Chemical Pathology and Haematology;
- creates or resets the fictional Tavnit staff with ONE fresh random password,
  printed once at the end (save it). Managers and Chief Scientists set up two-step
  sign-in again on their next sign-in;
- loads the default tests, sets prices, names containers by what they contain;
- adds two doctors and patients whose samples sit in every state: awaiting payment,
  awaiting collection, collected, on the worklist, waiting for verification (one
  critical), released, amended, rejected with a recollection, and haematology.

Everything is invented: names, phone numbers, results. Safe to run again: staff
passwords are reset, and the patients are only added the first time.
"""

import argparse
import asyncio
import getpass
import os
import secrets
import sys
from datetime import date
from typing import Any
from uuid import UUID

from cryptography.fernet import Fernet

PRICES_NAIRA = {
    "FBS": 1500,
    "RBS": 1500,
    "EUCR": 6000,
    "LFT": 7000,
    "LIPID": 5000,
    "URIC": 2500,
    "FBC": 4000,
    "ESR": 1500,
    "FILM": 3000,
    "GROUP": 1500,
    "GENO": 3000,
}
CONTAINERS = {  # by what they contain, never cap colour (decision 048)
    "SERUM": "Plain or serum-separator (gel) tube",
    "FLUORIDE": "Fluoride oxalate tube",
    "EDTA": "EDTA tube",
}


# (key, full name, email name, role, sections). The key is how the scenarios refer to
# each person. Every name is invented; emails use the reserved .example domain.
DEMO_PEOPLE: tuple[tuple[str, str, str, str, tuple[str, ...]], ...] = (
    ("manager", "Adaeze Nwankwo", "adaeze", "manager", ()),
    ("chem_chief", "Babatunde Ojo", "babatunde", "chief_scientist", ("chem_path",)),
    ("haem_chief", "Halima Sani", "halima", "chief_scientist", ("haematology",)),
    ("micro_chief", "Chukwuma Eze", "chukwuma", "chief_scientist", ("microbiology",)),
    ("chem", "Kemi Alade", "kemi", "lab_scientist", ("chem_path",)),
    ("haem", "Ibrahim Danjuma", "ibrahim", "lab_scientist", ("haematology",)),
    ("micro", "Ifeanyi Okeke", "ifeanyi", "lab_scientist", ("microbiology",)),
    ("desk", "Grace Etim", "grace", "front_desk", ()),
)
TAVNIT_KEYS = {  # dev_db's Tavnit staff, by email name
    "ifeoma": "manager",
    "tunde": "chem_chief",
    "amina": "haem_chief",
    "emeka": "micro_chief",
    "chidinma": "chem",
    "musa": "haem",
    "blessing": "desk",
}


def people_for(slug: str) -> list[tuple[str, str, str, str, tuple[str, ...]]]:
    """(key, full name, email, role, sections) for this lab's demo staff."""
    if slug == "tavnit":
        from app.scripts.dev_db import STAFF

        return [
            (TAVNIT_KEYS[email.split("@")[0]], name, email, role, sections)
            for name, email, role, sections in STAFF
        ]
    return [
        (key, name, f"{local}@{slug}.example", role, sections)
        for key, name, local, role, sections in DEMO_PEOPLE
    ]


def _configure(staging: bool) -> None:
    """Settings must be in place before any app module is imported."""
    if not staging:
        return
    url = os.environ.get("MIGRATION_DATABASE_URL") or getpass.getpass(
        "Staging database owner URL (Session pooler, postgresql+psycopg://…): "
    )
    url = url.strip()
    if not url.startswith("postgresql+psycopg://"):
        sys.exit("The URL must start with postgresql+psycopg://")
    os.environ.update(
        {
            "ENVIRONMENT": "staging",
            "DATABASE_URL": url,
            "PLATFORM_DATABASE_URL": url,
            "MIGRATION_DATABASE_URL": url,
            "PUBLIC_WEB_URL": os.environ.get("DEMO_WEB_URL", "https://aliquot-labs.vercel.app"),
            # Used only inside this script's process; nothing is signed or stored with them.
            "JWT_SECRET": secrets.token_urlsafe(48),
            "TOTP_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "STORAGE_BACKEND": "local",
        }
    )
    os.environ.setdefault("PLATFORM_NAME", "Aliquot")
    os.environ.setdefault("PLATFORM_DOMAIN", "aliquot-labs.vercel.app")
    os.environ.setdefault("TENANT_MODE", "path")


async def _seed(slug: str, password: str, create: str | None) -> list[str]:
    # Imported here: settings are configured first (see _configure).
    from sqlalchemy import create_engine, text

    from app.core.config import get_settings
    from app.core.ids import uuid7
    from app.core.security import AccessClaims, hash_password
    from app.modules.auth.service import ClientInfo

    client = ClientInfo(ip=None, user_agent="demo_seed")
    notes: list[str] = []

    # ── The lab, its sections and its people: as the database owner, like dev_db.
    # The app's own role may not create staff or turn sections on, and rightly so.
    owner = create_engine(get_settings().migration_database_url or "")
    with owner.begin() as session:
        able = session.execute(
            text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).scalar()
        if not able:
            sys.exit("Use the database OWNER URL (it must be able to write every lab's rows).")
        lab = (
            session.execute(
                text("SELECT id, name, status FROM public_lab_by_slug(:slug)"), {"slug": slug}
            )
        ).first()
        if lab is None and create:
            session.execute(
                text("INSERT INTO labs (id, name, slug) VALUES (:id, :name, :slug)"),
                {"id": uuid7(), "name": create, "slug": slug},
            )
            notes.append(f"Created {create} at /l/{slug}.")
            lab = (
                session.execute(
                    text("SELECT id, name, status FROM public_lab_by_slug(:slug)"),
                    {"slug": slug},
                )
            ).first()
        if lab is None:
            sys.exit(f"No lab at /l/{slug}. Create it in the console, or pass --create NAME.")
        if lab.status != "active":
            sys.exit(f"{lab.name} is {lab.status}. Reactivate it in the console first.")
        lab_id: UUID = lab.id
        session.execute(
            text("SELECT set_config('app.current_lab_id', :lab, true)"), {"lab": str(lab_id)}
        )
        for section in ("chem_path", "haematology", "microbiology"):
            session.execute(
                text(
                    "INSERT INTO lab_sections (lab_id, section) VALUES (:lab, :section) "
                    "ON CONFLICT (lab_id, section) DO UPDATE SET enabled = true"
                ),
                {"lab": lab_id, "section": section},
            )
        hashed = hash_password(password)
        claims: dict[str, AccessClaims] = {}
        for key, full_name, email, role, sections in people_for(slug):
            found = (
                session.execute(
                    text("SELECT id FROM users WHERE lab_id = :lab AND email = :email"),
                    {"lab": lab_id, "email": email},
                )
            ).first()
            if found:
                user_id = found.id
                # Fresh password; two-step sign-in set up again on next sign-in.
                session.execute(
                    text(
                        "UPDATE users SET password_hash = :hash, status = 'active', "
                        "totp_secret_enc = NULL, totp_last_step = NULL, "
                        "totp_failed_attempts = 0, totp_locked_until = NULL WHERE id = :id"
                    ),
                    {"hash": hashed, "id": user_id},
                )
            else:
                user_id = uuid7()
                session.execute(
                    text(
                        "INSERT INTO users (id, lab_id, full_name, email, password_hash, status) "
                        "VALUES (:id, :lab, :name, :email, :hash, 'active')"
                    ),
                    {
                        "id": user_id,
                        "lab": lab_id,
                        "name": full_name,
                        "email": email,
                        "hash": hashed,
                    },
                )
                session.execute(
                    text(
                        "INSERT INTO user_roles (lab_id, user_id, role) VALUES (:lab, :user, :role)"
                    ),
                    {"lab": lab_id, "user": user_id, "role": role},
                )
                for section in sections:
                    session.execute(
                        text(
                            "INSERT INTO user_sections (lab_id, user_id, section) "
                            "VALUES (:lab, :user, :section)"
                        ),
                        {"lab": lab_id, "user": user_id, "section": section},
                    )
            claims[key] = AccessClaims(
                user_id=user_id,
                lab_id=lab_id,
                session_id=uuid7(),
                roles=(role,),
                sections=sections,
            )
        existing = {
            (row.surname, row.other_names)
            for row in session.execute(
                text("SELECT surname, other_names FROM patients WHERE lab_id = :lab"),
                {"lab": lab_id},
            )
        }
    # Prove the staff were really saved before going on (counts only: no names logged).
    with owner.connect() as check:
        who = check.execute(
            text(
                "SELECT current_user AS role, rolsuper, rolbypassrls FROM pg_roles "
                "WHERE rolname = current_user"
            )
        ).one()
        saved = check.execute(
            text("SELECT count(*) FROM users WHERE lab_id = :lab"), {"lab": lab_id}
        ).scalar()
        print(f"[check] role={who.role} super={who.rolsuper} bypass={who.rolbypassrls} "
              f"lab_staff={saved}")
    owner.dispose()
    from app.core.db import lab_transaction as _lt
    from app.core.db import transaction as _tx

    async with _tx() as probe:
        row = (
            await probe.execute(
                text(
                    "SELECT current_user AS role, current_database() AS db, "
                    "inet_server_port() AS port, (SELECT count(*) FROM users WHERE lab_id = :lab) AS n, "
                    "(SELECT count(*) FROM users WHERE lab_id = :lab AND id = :uid) AS mine"
                ),
                {"lab": lab_id, "uid": claims["manager"].user_id},
            )
        ).one()
        print(f"[check-app] role={row.role} db={row.db} port={row.port} n={row.n} mine={row.mine}")
    async with _lt(lab_id) as probe:
        n = (await probe.execute(text("SELECT count(*) FROM users"))).scalar()
        print(f"[check-app-lab] users visible in lab transaction={n}")

    from app.modules.catalogue import service as catalogue
    from app.modules.catalogue.schemas import UpdateSpecimenRequest, UpdateTestRequest

    manager = claims["manager"]
    await catalogue.load_defaults(manager, None, client)
    for test in await catalogue.list_tests(manager):
        naira = PRICES_NAIRA.get(test.code)
        if naira is not None and test.price_kobo != naira * 100:
            await catalogue.update_test(
                manager, test.id, UpdateTestRequest(price_kobo=naira * 100), None, client
            )
    for specimen in await catalogue.list_specimens(manager):
        wanted = CONTAINERS.get(specimen.code)
        if wanted and specimen.container != wanted:
            await catalogue.update_specimen(
                manager, specimen.id, UpdateSpecimenRequest(container=wanted), None, client
            )
    notes.append("Default tests loaded and priced; containers named by what they contain.")
    from app.modules.tenants import service as tenants
    from app.modules.tenants.schemas import LabSettingsUpdate

    await tenants.update_lab_settings(
        manager, LabSettingsUpdate(escalation_minutes=5), None, client
    )
    notes.append("Critical alerts move up a level after 5 minutes (a lab setting).")

    await _scenarios(claims, client, notes, existing)
    return notes


class _Exists(Exception):
    """This demo patient is already in the lab: their scenario is left as it is."""


async def _scenarios(
    claims: dict[str, Any], client: Any, notes: list[str], existing: set[tuple[str, str]]
) -> None:
    from app.modules.catalogue import service as catalogue
    from app.modules.patients import service as patients
    from app.modules.patients.schemas import AddDoctorRequest, RegisterRequest
    from app.modules.requests import service as requests
    from app.modules.requests.schemas import CreateRequest, PaymentRequest
    from app.modules.results import service as results
    from app.modules.results.schemas import AmendRequest, SaveResultsRequest
    from app.modules.samples import service as samples
    from app.modules.samples.schemas import CollectRequest, RejectRequest

    desk, manager = claims["desk"], claims["manager"]
    chem, chem_chief = claims["chem"], claims["chem_chief"]
    haem, haem_chief = claims["haem"], claims["haem_chief"]
    tests = {t.code: t.id for t in await catalogue.list_tests(manager)}

    async def doctor(name: str, phone: str, facility: str) -> UUID:
        for found in await patients.search_doctors(desk, name):
            if found.name == name:
                return found.id
        body = AddDoctorRequest(name=name, phone=phone, facility=facility)
        return (await patients.add_doctor(desk, body, None, client)).id  # type: ignore[union-attr]

    async def patient(surname: str, other: str, sex: str, dob: date, phone: str) -> UUID:
        if (surname, other) in existing:
            raise _Exists
        body = RegisterRequest.model_validate(
            {
                "surname": surname,
                "other_names": other,
                "sex": sex,
                "date_of_birth": dob.isoformat(),
                "phone": phone,
                "confirm_new": True,
            }
        )
        return (await patients.register(desk, body, None, client)).id  # type: ignore[union-attr]

    async def request(
        who: UUID, codes: list[str], doc: UUID | None, *, stat: bool = False, details: str = ""
    ) -> Any:
        body = CreateRequest.model_validate(
            {
                "patient_id": who,
                "doctor_id": doc,
                "priority": "stat" if stat else "routine",
                "clinical_details": details or None,
                "test_ids": [tests[c] for c in codes],
            }
        )
        return await requests.create(desk, body, None, client)

    async def paid_and_collected(made: Any, *, collect: bool = True) -> None:
        body = PaymentRequest.model_validate({"method": "cash", "amount_kobo": made.amount_kobo})
        await requests.record_payment(desk, made.id, body, None, client)
        if collect:
            for container in made.containers:
                await samples.collect(desk, container.id, CollectRequest(), None, client)

    async def receive(who: Any, made: Any) -> None:
        for container in made.containers:
            await samples.receive(who, container.id, None, client)

    async def enter(who: Any, made: Any, values: dict[str, str]) -> None:
        for container in made.containers:
            sheet = await results.sheet(who, container.id)
            body = []
            for test in sheet.tests:
                ids = {p.code: p.id for p in test.parameters}
                typed = [
                    {"parameter_id": ids[c], "value": v} for c, v in values.items() if c in ids
                ]
                if typed:
                    body.append({"test_id": test.id, "values": typed})
            if body:
                request_body = SaveResultsRequest.model_validate({"tests": body})
                await results.save(who, container.id, request_body, None, client)

    async def verify(who: Any, made: Any) -> None:
        for container in made.containers:
            await results.verify(who, container.id, None, client)

    adeyemi = await doctor("Dr Ngozi Adeyemi", "2348000000101", "Example General Hospital")
    okafor = await doctor("Dr Femi Okafor", "2348000000102", "Lagoon Clinic (fictional)")
    eucr = {"NA": "140", "K": "6.5", "CL": "104", "HCO3": "24", "UREA": "5.0", "CREA": "88"}
    fbc_ok = {
        "WBC": "6.4",
        "RBC": "4.52",
        "HB": "12.8",
        "HCT": "38.9",
        "MCV": "86",
        "MCH": "28.3",
        "MCHC": "32.9",
        "RDW": "13.1",
        "PLT": "254",
        "NEUTP": "55.0",
        "LYMPHP": "35.0",
        "MONOP": "6.0",
        "EOSP": "3.5",
        "BASOP": "0.5",
    }

    async def released_and_amended() -> None:
        """E/U/Cr with a critical potassium: released, then amended after a re-run."""
        who = await patient("Okonkwo", "Emeka", "M", date(1966, 3, 10), "2348000000201")
        made = await request(who, ["EUCR"], adeyemi, stat=True, details="Weakness; on lisinopril")
        await paid_and_collected(made)
        await receive(chem, made)
        await enter(chem, made, eucr)
        await verify(chem_chief, made)
        sample = made.containers[0].id
        sheet = await results.sheet(chem_chief, sample)
        k = next(p for t in sheet.tests for p in t.parameters if p.code == "K")
        body = AmendRequest.model_validate(
            {
                "reason": "Haemolysed sample; re-run on a fresh collection",
                "tests": [
                    {
                        "test_id": sheet.tests[0].id,
                        "values": [{"parameter_id": k.id, "value": "6.3"}],
                    }
                ],
            }
        )
        await results.amend(chem_chief, sample, body, None, client)

    async def awaiting_verification() -> None:
        """A critical glucose and a lipid profile, entered: waiting for the Chief."""
        who = await patient("Eze", "Ngozi", "F", date(1985, 7, 2), "2348000000202")
        made = await request(who, ["FBS", "LIPID"], okafor, details="Known diabetic; dizziness")
        await paid_and_collected(made)
        await receive(chem, made)
        await enter(chem, made, {"GLU": "1.9", "CHOL": "6.1", "TG": "5.0", "HDL": "1.1"})

    async def on_chem_worklist() -> None:
        """A child's glucose, received: no adult range applies."""
        who = await patient("Obi", "Ada", "F", date(2016, 6, 1), "2348000000203")
        made = await request(who, ["FBS"], None)
        await paid_and_collected(made)
        await receive(chem, made)

    async def at_reception() -> None:
        who = await patient("Okafor", "Chinedu", "M", date(1979, 11, 23), "2348000000204")
        await paid_and_collected(await request(who, ["EUCR", "LFT"], adeyemi))

    async def to_collect() -> None:
        who = await patient("Bello", "Fatima", "F", date(1992, 2, 14), "2348000000205")
        await paid_and_collected(await request(who, ["LFT"], okafor), collect=False)

    async def awaiting_payment() -> None:
        who = await patient("Nwosu", "Kelechi", "M", date(2001, 9, 30), "2348000000206")
        await request(who, ["URIC"], None)

    async def rejected() -> None:
        """Haemolysed at reception: a recollection waits for a new label."""
        who = await patient("Adebayo", "Tola", "F", date(1970, 4, 18), "2348000000207")
        made = await request(who, ["EUCR"], adeyemi)
        await paid_and_collected(made)
        body = RejectRequest.model_validate({"reason": "haemolysed"})
        await samples.reject(chem, made.containers[0].id, body, None, client)

    async def haematology_released() -> None:
        who = await patient("Bello", "Amina", "F", date(1990, 5, 1), "2348000000208")
        made = await request(who, ["FBC", "GENO", "FILM"], okafor)
        await paid_and_collected(made)
        await receive(haem, made)
        film = {
            "RBCMORPH": "Normocytic normochromic",
            "WBCMORPH": "Normal in number and morphology",
            "PLTMORPH": "Adequate",
            "MP": "Not seen",
            "FILMNOTE": "Normal blood picture.",
        }
        await enter(haem, made, {**fbc_ok, **film, "GENO": "AS"})
        await verify(haem_chief, made)

    async def haematology_critical() -> None:
        """A critical Hb waiting for verification: an alert for Amina (Chief, Haematology)."""
        who = await patient("Ali", "Yusuf", "M", date(1975, 1, 9), "2348000000209")
        made = await request(who, ["FBC"], adeyemi, stat=True, details="Fatigue; pallor")
        await paid_and_collected(made)
        await receive(haem, made)
        low = {"HB": "6.2", "HCT": "19.5", "MCV": "62", "MCH": "19.1", "RDW": "19.4"}
        await enter(haem, made, {**fbc_ok, **low})

    async def on_haem_worklist() -> None:
        who = await patient("Ibrahim", "Zainab", "F", date(1998, 8, 12), "2348000000210")
        made = await request(who, ["FBC", "ESR"], None)
        await paid_and_collected(made)
        await receive(haem, made)

    made = skipped = 0
    for scenario in (
        released_and_amended,
        awaiting_verification,
        on_chem_worklist,
        at_reception,
        to_collect,
        awaiting_payment,
        rejected,
        haematology_released,
        haematology_critical,
        on_haem_worklist,
    ):
        try:
            await scenario()
            made += 1
        except _Exists:
            skipped += 1
    notes.append(f"Demo patients: {made} added, {skipped} already there (left as they were).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill a lab with fictional demo data.")
    parser.add_argument("--staging", action="store_true", help="seed the staging database")
    parser.add_argument("--lab", default="tavnit", help="the lab's address (slug)")
    parser.add_argument("--create", metavar="NAME", help="create the lab with this name if missing")
    args = parser.parse_args()
    _configure(args.staging)

    from app.core.config import get_settings

    if not args.staging and get_settings().environment != "local":
        sys.exit("Without --staging this only runs with ENVIRONMENT=local.")
    given = os.environ.get("DEMO_PASSWORD")
    if not given and os.environ.get("GITHUB_ACTIONS"):
        # A password made here would be printed into a public Actions log.
        sys.exit("Set the DEMO_PASSWORD repository secret first; no password was changed.")
    password = given or secrets.token_urlsafe(12)
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    notes = asyncio.run(_seed(args.lab, password, args.create), loop_factory=loop_factory)

    print("\n".join(notes))
    if given:
        print(f"\nStaff of /l/{args.lab} use the password you set (DEMO_PASSWORD).")
    else:
        print(f"\nStaff of /l/{args.lab} (one password for all, shown once, save it): {password}")
    for _key, full_name, email, role, sections in people_for(args.lab):
        where = f", {', '.join(sections)}" if sections else ""
        print(f"  {email:<32} {full_name} ({role}{where})")
    print("\nManagers and Chief Scientists set up two-step sign-in on their next sign-in.")


if __name__ == "__main__":
    main()
