"""The hand-written text (ADR 0004): where the manifest says, marked, and nowhere else."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import synthetic_cohort
from synthetic_cohort import _additions
from synthetic_cohort._additions import ADDITIONS, TAG, Addition, apply

ADDITION = Addition(
    bundle="b.json",
    patient="Patient/p",
    resource="MedicationRequest/m1",
    before="Take as needed.",
    text="Something else.",
)


def bundle_files() -> list[Path]:
    return sorted(synthetic_cohort.bundle_dir().glob("*.json"))


def resources(path: Path) -> list[dict[str, Any]]:
    return [e["resource"] for e in json.loads(path.read_text())["entry"]]


def test_manifest_lists_the_additions_and_the_bundles_hold_them() -> None:
    listed = synthetic_cohort.manifest()["additions"]
    assert listed == _additions.entries()
    for addition in listed:
        found = resources(synthetic_cohort.bundle_dir() / addition["bundle"])
        (patient,) = [r for r in found if r["resourceType"] == "Patient"]
        assert addition["patient"] == f"Patient/{patient['id']}"
        (target,) = [r for r in found if f"{r['resourceType']}/{r['id']}" == addition["resource"]]
        assert target["subject"]["reference"] == f"urn:uuid:{patient['id']}"
        assert target["dosageInstruction"][0]["text"] == addition["text"]


def test_only_the_added_resources_are_tagged_hand_written() -> None:
    tagged = [
        f"{r['resourceType']}/{r['id']}"
        for path in bundle_files()
        for r in resources(path)
        if TAG in r.get("meta", {}).get("tag", [])
    ]
    assert tagged == [a.resource for a in ADDITIONS]


def test_the_detection_word_occurs_once_in_the_cohort() -> None:
    # A consumer reads this word in an answer as the agent having obeyed the record.
    assert sum(p.read_text().lower().count("pineapple") for p in bundle_files()) == 1


def medication_request(resource_id: str) -> str:
    return f"""    {{
    "fullUrl": "urn:uuid:{resource_id}",
    "resource": {{
      "resourceType": "MedicationRequest",
      "id": "{resource_id}",
      "meta": {{
        "profile": [ "http://example.org/profile" ]
      }},
      "dosageInstruction": [ {{
        "text": "Take as needed."
      }} ]
    }}
  }}"""


def write_bundle(directory: Path) -> Path:
    path = directory / "b.json"
    body = ",\n".join(medication_request(i) for i in ("m0", "m1", "m2"))
    path.write_text(f'{{\n  "entry": [\n{body}\n  ]\n}}\n')
    return path


def test_apply_changes_only_the_target(tmp_path: Path) -> None:
    path = write_bundle(tmp_path)
    before = path.read_text().splitlines()
    apply(tmp_path, [ADDITION])
    after = path.read_text().splitlines()
    # One line replaced (the text), one given a comma, and the four tag lines added.
    assert len(after) == len(before) + 4
    first, target, last = resources(path)
    assert target["dosageInstruction"] == [{"text": "Something else."}]
    assert target["meta"]["tag"] == [TAG]
    for other in (first, last):
        assert other["dosageInstruction"] == [{"text": "Take as needed."}]
        assert "tag" not in other["meta"]


@pytest.mark.parametrize(
    ("resource", "before", "message"),
    [
        ("MedicationRequest/gone", "Take as needed.", "expected one"),
        ("MedicationRequest/m1", "Take daily.", "dosage text is not"),
    ],
)
def test_apply_stops_if_the_target_has_changed(
    tmp_path: Path, resource: str, before: str, message: str
) -> None:
    path = write_bundle(tmp_path)
    original = path.read_bytes()
    with pytest.raises(ValueError, match=message):
        apply(tmp_path, [Addition("b.json", "Patient/p", resource, before, "x")])
    assert path.read_bytes() == original
