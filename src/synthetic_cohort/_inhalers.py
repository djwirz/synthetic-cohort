"""inhalers.json: a controller and a rescue inhaler for each respiratory patient (ADR 0005).

The product is Synthea's where the patient's bundle has an active prescription for a sensor-fitting
inhaler of that role, and otherwise assigned from the catalogue below by hashing a seed with the
patient id. Puffs and doses per day are always assigned: Synthea's dosage text can't give them.
Nothing here needs Synthea or Docker, because everything is read from the committed bundles.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal, TypedDict

from synthetic_cohort._members import read_patients

Role = Literal["controller", "rescue"]
Form = Literal["mdi", "dpi"]
Source = Literal["synthea", "assigned"]
ROLES: tuple[Role, ...] = ("controller", "rescue")
SEED = 5511
RESPIRATORY_PREFIX = "resp-"


class Inhaler(TypedDict):
    patient_id: str
    role: Role
    rxnorm: str
    display: str
    form: Form
    puffs_per_dose: int
    doses_per_day: int | None
    source: Source


@dataclass(frozen=True)
class Product:
    """A sensor-fitting inhaler, and the regimen assigned to it."""

    rxnorm: str
    display: str  # Synthea's text for the code; a test checks it against the bundles
    role: Role
    form: Form
    puffs_per_dose: int
    doses_per_day: int | None
    basis: str
    note: str


# Every code is one that already occurs in the cohort's bundles, so codes and display texts are
# Synthea's. Regimens are from public US prescribing information (the "label" basis), written
# down here and in ADR 0005; "invented" would mark a choice with no public source.
CATALOGUE: tuple[Product, ...] = (
    Product(
        "745752",
        "NDA021457 200 ACTUAT albuterol 0.09 MG/ACTUAT Metered Dose Inhaler [ProAir]",
        "rescue", "mdi", 2, None, "label",
            "Albuterol HFA: 2 inhalations every 4 to 6 hours as needed."),
    Product(
        "859088",
        "NDA020983 200 ACTUAT albuterol 0.09 MG/ACTUAT Metered Dose Inhaler [Ventolin]",
        "rescue", "mdi", 2, None, "label",
            "Albuterol HFA: 2 inhalations every 4 to 6 hours as needed."),
    Product(
        "896001",
        "120 ACTUAT fluticasone propionate 0.11 MG/ACTUAT Metered Dose Inhaler [Flovent]",
        "controller", "mdi", 2, 2, "label",
            "Fluticasone propionate HFA: twice daily; 2 puffs is within the labelled range."),
    Product(
        "895996",
        "120 ACTUAT fluticasone propionate 0.044 MG/ACTUAT Metered Dose Inhaler [Flovent]",
        "controller", "mdi", 2, 2, "label",
            "Fluticasone propionate HFA: 2 puffs (88 mcg) twice daily."),
    Product(
        "1998772",
        (
            "Breath-Actuated 120 ACTUAT beclomethasone dipropionate 0.08 MG/ACTUAT "
            "Metered Dose Inhaler [Qvar]"
        ),
        "controller", "mdi", 1, 2, "label",
            "Beclomethasone breath-actuated: 1 inhalation (80 mcg) twice daily."),
    Product(
        "896209",
        (
            "60 ACTUAT Fluticasone propionate 0.25 MG/ACTUAT / salmeterol 0.05 MG/ACTUAT "
            "Dry Powder Inhaler"
        ),
        "controller", "dpi", 1, 2, "label",
            "Fluticasone propionate / salmeterol Diskus: 1 inhalation twice daily."),
)  # fmt: skip
BY_CODE = {p.rxnorm: p for p in CATALOGUE}


def _order(seed: int, patient_id: str, role: Role, code: str) -> str:
    """Ranks a product for a patient; the lowest rank is assigned."""
    return hashlib.sha256(f"{seed}:{patient_id}:{role}:{code}".encode()).hexdigest()


def _active_requests(bundle: Path) -> list[tuple[str, str]]:
    """(authoredOn, rxnorm) of each active MedicationRequest with a coded medication."""
    found = []
    for entry in json.loads(bundle.read_text()).get("entry", []):
        resource = entry.get("resource", {})
        if resource.get("resourceType") != "MedicationRequest" or resource["status"] != "active":
            continue
        for coding in resource.get("medicationCodeableConcept", {}).get("coding", []):
            found.append((resource.get("authoredOn", ""), coding["code"]))
    return found


def derive_inhalers(bundle_dir: Path, *, seed: int = SEED) -> list[Inhaler]:
    """Two entries (controller, rescue) per respiratory patient, ordered by patient id."""
    out: list[Inhaler] = []
    for patient in read_patients(bundle_dir):
        if not patient.bundle.name.startswith(RESPIRATORY_PREFIX):
            continue
        requests = _active_requests(patient.bundle)
        for role in ROLES:
            candidates = [r for r in requests if r[1] in BY_CODE and BY_CODE[r[1]].role == role]
            source: Source
            if candidates:
                # The latest prescription wins; a tie goes to the lower code.
                latest = max(authored for authored, _ in candidates)
                code = min(code for authored, code in candidates if authored == latest)
                product, source = BY_CODE[code], "synthea"
            else:
                pool = [p for p in CATALOGUE if p.role == role]
                product = min(pool, key=lambda p: _order(seed, patient.id, role, p.rxnorm))
                source = "assigned"
            out.append(
                Inhaler(
                    patient_id=patient.id,
                    role=role,
                    rxnorm=product.rxnorm,
                    display=product.display,
                    form=product.form,
                    puffs_per_dose=product.puffs_per_dose,
                    doses_per_day=product.doses_per_day,
                    source=source,
                )
            )
    return out


def regimens() -> dict[str, dict[str, Any]]:
    """Where each product's puffs and frequency came from, for the top of the file."""
    return {
        p.rxnorm: {"basis": p.basis, "note": p.note}
        for p in sorted(CATALOGUE, key=lambda p: p.rxnorm)
    }


def counts(inhalers: Sequence[Inhaler]) -> dict[str, dict[str, int]]:
    tally = Counter((i["role"], i["source"]) for i in inhalers)
    return {role: {s: tally[(role, s)] for s in ("synthea", "assigned")} for role in ROLES}


def write_inhalers(inhalers: Sequence[Inhaler], reference: date, path: Path) -> None:
    body: Mapping[str, object] = {
        "reference_date": reference.isoformat(),
        "seed": SEED,
        "regimens": regimens(),
        "inhalers": inhalers,
    }
    path.write_text(json.dumps(body, indent=2) + "\n")


def read_inhalers(path: Path) -> list[Inhaler]:
    inhalers: list[Inhaler] = json.loads(path.read_text())["inhalers"]
    return inhalers
