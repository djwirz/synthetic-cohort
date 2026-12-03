"""inhalers.json: the derivation on small made-up bundles, and the committed file (ADR 0005)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

import synthetic_cohort
from synthetic_cohort._inhalers import (
    BY_CODE,
    CATALOGUE,
    counts,
    derive_inhalers,
    regimens,
)
from synthetic_cohort._manifest import inhalers_entry
from synthetic_cohort._paths import BUNDLE_DIR, INHALERS, MEMBERS

ALBUTEROL_PROAIR, ALBUTEROL_VENTOLIN = "745752", "859088"
FLOVENT, DISKUS = "896001", "896209"
NEBULIZER = "245314"

# The sha256 of members.json and one digest over every bundle's name and sha256, as of v0.2.0.
# inhalers.json must not change either. A later change to the data updates these on purpose,
# with its own ADR.
V0_2_0_MEMBERS_SHA256 = "3fa3c7cb297b083a4b914882eb4ec295006e3a66aa89ce49c1fda26261e95e98"
V0_2_0_BUNDLES_DIGEST = "72111263174b4f0c7720ea89c193ad75c055ac92e178690f9327ee5a4b5c3b03"


def request(code: str, authored: str, status: str = "active") -> dict[str, Any]:
    return {
        "resource": {
            "resourceType": "MedicationRequest",
            "status": status,
            "authoredOn": authored,
            "medicationCodeableConcept": {"coding": [{"code": code, "display": f"drug {code}"}]},
        }
    }


def write_patient(directory: Path, name: str, pid: str, requests: list[dict[str, Any]]) -> None:
    patient = {
        "resource": {
            "resourceType": "Patient",
            "id": pid,
            "name": [{"use": "official", "given": ["T"], "family": "F"}],
            "birthDate": "1980-01-01",
        }
    }
    body = {"entry": [patient, *requests]}
    (directory / f"{name}-{pid}.json").write_text(json.dumps(body))


def by_role(inhalers: list[Any], pid: str) -> dict[str, Any]:
    return {i["role"]: i for i in inhalers if i["patient_id"] == pid}


def test_synthea_product_is_kept_and_nebulizers_are_ignored(tmp_path: Path) -> None:
    write_patient(
        tmp_path,
        "resp",
        "p1",
        [
            request(NEBULIZER, "2026-01-01"),
            request(DISKUS, "2025-01-01"),
            request(ALBUTEROL_PROAIR, "2025-01-01"),
        ],
    )
    got = by_role(derive_inhalers(tmp_path), "p1")
    assert (got["controller"]["rxnorm"], got["controller"]["source"]) == (DISKUS, "synthea")
    assert (got["rescue"]["rxnorm"], got["rescue"]["source"]) == (ALBUTEROL_PROAIR, "synthea")


def test_missing_roles_are_assigned_from_that_roles_catalogue(tmp_path: Path) -> None:
    write_patient(tmp_path, "resp", "p1", [request(NEBULIZER, "2026-01-01")])
    got = by_role(derive_inhalers(tmp_path), "p1")
    assert {i["source"] for i in got.values()} == {"assigned"}
    assert BY_CODE[got["controller"]["rxnorm"]].role == "controller"
    assert BY_CODE[got["rescue"]["rxnorm"]].role == "rescue"


def test_inactive_prescriptions_do_not_count(tmp_path: Path) -> None:
    write_patient(tmp_path, "resp", "p1", [request(FLOVENT, "2026-01-01", status="completed")])
    assert by_role(derive_inhalers(tmp_path), "p1")["controller"]["source"] == "assigned"


def test_latest_prescription_wins_and_a_tie_goes_to_the_lower_code(tmp_path: Path) -> None:
    write_patient(
        tmp_path,
        "resp",
        "p1",
        [request(FLOVENT, "2025-01-01"), request(DISKUS, "2026-01-01")],
    )
    write_patient(
        tmp_path,
        "resp",
        "p2",
        [request(ALBUTEROL_PROAIR, "2026-01-01"), request(ALBUTEROL_VENTOLIN, "2026-01-01")],
    )
    got = derive_inhalers(tmp_path)
    assert by_role(got, "p1")["controller"]["rxnorm"] == DISKUS
    assert by_role(got, "p2")["rescue"]["rxnorm"] == ALBUTEROL_PROAIR


def test_only_the_respiratory_run_gets_inhalers(tmp_path: Path) -> None:
    write_patient(tmp_path, "general", "g1", [])
    write_patient(tmp_path, "resp", "p1", [])
    assert {i["patient_id"] for i in derive_inhalers(tmp_path)} == {"p1"}


def test_same_output_twice_and_another_seed_differs(tmp_path: Path) -> None:
    for n in range(12):
        write_patient(tmp_path, "resp", f"p{n:02}", [])
    first = derive_inhalers(tmp_path)
    assert first == derive_inhalers(tmp_path)
    assert [i["patient_id"] for i in first] == sorted(i["patient_id"] for i in first)
    assert derive_inhalers(tmp_path, seed=1) != first
    # The choice depends on the patient, not just the role: both products of a role occur.
    assert {i["rxnorm"] for i in first if i["role"] == "rescue"} == {"745752", "859088"}


# The committed file.


def test_committed_file_is_what_the_bundles_derive() -> None:
    """Regenerating needs no Synthea: the file is a pure function of the bundles and the seed."""
    assert synthetic_cohort.inhalers() == derive_inhalers(BUNDLE_DIR)


def test_inhalers_entry_in_the_manifest_matches_the_file() -> None:
    assert inhalers_entry(INHALERS) == synthetic_cohort.manifest()["inhalers"]


def test_bundles_and_members_are_byte_identical_to_v0_2_0() -> None:
    digest = hashlib.sha256()
    for path in sorted(BUNDLE_DIR.glob("*.json")):
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        digest.update(f"{path.name}:{sha}\n".encode())
    assert digest.hexdigest() == V0_2_0_BUNDLES_DIGEST
    assert hashlib.sha256(MEMBERS.read_bytes()).hexdigest() == V0_2_0_MEMBERS_SHA256


def test_each_respiratory_patient_has_one_controller_and_one_rescue() -> None:
    inhalers = synthetic_cohort.inhalers()
    resp = {p.id for p in synthetic_cohort.patients() if p.bundle.name.startswith("resp-")}
    assert len(resp) == 20
    assert len(inhalers) == 40
    assert {(i["patient_id"], i["role"]) for i in inhalers} == {
        (pid, role) for pid in resp for role in ("controller", "rescue")
    }


def test_counts_of_synthea_and_assigned() -> None:
    assert counts(synthetic_cohort.inhalers()) == {
        "controller": {"synthea": 17, "assigned": 3},
        "rescue": {"synthea": 5, "assigned": 15},
    }


def test_synthea_entries_are_active_prescriptions_in_that_patients_bundle() -> None:
    bundles = {p.id: p.bundle for p in synthetic_cohort.patients()}
    for item in synthetic_cohort.inhalers():
        if item["source"] != "synthea":
            continue
        entries = json.loads(bundles[item["patient_id"]].read_text())["entry"]
        active = {
            c["code"]
            for e in entries
            if e["resource"]["resourceType"] == "MedicationRequest"
            and e["resource"]["status"] == "active"
            for c in e["resource"].get("medicationCodeableConcept", {}).get("coding", [])
        }
        assert item["rxnorm"] in active


def test_catalogue_displays_are_synthea_s_text() -> None:
    seen: dict[str, set[str]] = {}
    for path in BUNDLE_DIR.glob("resp-*.json"):
        for e in json.loads(path.read_text()).get("entry", []):
            for c in e["resource"].get("medicationCodeableConcept", {}).get("coding", []):
                seen.setdefault(c["code"], set()).add(c["display"])
    for product in CATALOGUE:
        assert seen[product.rxnorm] == {product.display}


def test_regimens_are_whole_numbers_and_say_where_they_came_from() -> None:
    table = regimens()
    for item in synthetic_cohort.inhalers():
        assert item["puffs_per_dose"] >= 1
        if item["role"] == "rescue":
            assert item["doses_per_day"] is None
        else:
            assert isinstance(item["doses_per_day"], int)
            assert item["doses_per_day"] >= 1
        assert table[item["rxnorm"]]["basis"] in {"label", "invented"}
    assert json.loads(INHALERS.read_text())["regimens"] == table


@pytest.mark.parametrize("product", CATALOGUE, ids=lambda p: p.rxnorm)
def test_catalogue_forms_match_their_roles(product: Any) -> None:
    assert product.form in {"mdi", "dpi"}
    assert (product.doses_per_day is None) == (product.role == "rescue")
