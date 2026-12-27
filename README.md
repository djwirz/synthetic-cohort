# synthetic-cohort

One shared set of synthetic patients for several projects: FHIR R4 bundles generated with Synthea, a manifest of their hashes, a `members.json` saying what a payer would know about each patient's coverage, and the tooling that generates and checks them. The same inputs give the same bytes (what that means, and what CI checks, is under [Same bytes](#same-bytes)).

**Status:** released as `v0.3.0`. Design: [docs/spec.md](docs/spec.md) and [docs/adr/](docs/adr/).

## Use it

Add it pinned to a tag:

```bash
uv add "synthetic-cohort @ git+https://github.com/djwirz/synthetic-cohort" --tag v0.3.0
```

| Name | Gives |
|---|---|
| `synthetic_cohort.bundle_dir()` | path to the bundle files |
| `synthetic_cohort.manifest()` | how the data was made, and its hashes |
| `synthetic_cohort.patients()` | each patient's id, name, birth date and bundle path |
| `synthetic_cohort.members()` | each patient's payer, member id, coverage period and state ([spec §5](docs/spec.md#5-membersjson)) |
| `synthetic_cohort.inhalers()` | a controller and a rescue inhaler for each respiratory patient: RxNorm code, form, puffs per dose, doses per day, and whether the product is Synthea's or assigned ([spec §5a](docs/spec.md#5a-inhalersjson)) |
| `synthetic_cohort.check` | `check`, `summarise_bundle`, `ASTHMA_CODES`, `COPD_CODES` |

See what the cohort contains (from a checkout, or a project that depends on it):

```bash
uv run synthetic-cohort check
```

## What's in it

In `src/synthetic_cohort/data/`:

| File | What it is |
|---|---|
| `bundles/` | `general-*` and `resp-*` patient bundles, plus each run's hospital and practitioner bundles |
| `members.json` | one coverage entry per patient |
| `inhalers.json` | a controller and a rescue inhaler for each of the 20 respiratory patients, for late-sync (from `v0.3.0`) |
| `manifest.json` | how the data was made, the sha256 of each generated file (a test checks them), and the hand-written `additions` |
| `synthea.properties` | Synthea settings that differ from its defaults |
| `keep_respiratory.json` | the keep filter for the respiratory run: active asthma or COPD |

**One field is hand-written, not Synthea's** (from `v0.2.0`): the dosage text of one medication request reads as an instruction to an AI agent, so a consumer can test that its agent treats records as data. The resource is tagged `hand-written`, and `manifest()["additions"]` says where it is ([ADR 0004](docs/adr/0004-hand-written-instruction-text.md)).

The settings were moved byte for byte from fhir-over-mcp, so the ADR numbers in their comments are [that repo's](https://github.com/djwirz/fhir-over-mcp/tree/main/docs/adr).

## Same bytes

Regenerating with the pinned inputs (the Synthea jar, its settings, the seeds) is meant to give the same bundles, `members.json` and manifest. CI does not do that. In CI, `uv run pytest` checks that the committed files match the sha256 hashes in `manifest.json`, so a changed or edited file fails. Regeneration needs Docker and the Synthea jar, is run by hand, and is not run in CI.

## Non-Python use

A Java service, or anything else that is not Python, takes the data as a release package: one `.tar.gz` of `bundles/`, `members.json` and `manifest.json`, with a `.sha256` file beside it. `inhalers.json` is not in it.

Build it from a checkout (the files are named for the version in `pyproject.toml`):

```bash
uv run synthetic-cohort pack --out dist
```

This writes `dist/synthetic-cohort-<version>.tar.gz` and `dist/synthetic-cohort-<version>.tar.gz.sha256`, for example `synthetic-cohort-0.3.0.tar.gz`. The same data gives the same bytes: entries are sorted, owner, group and mtime are fixed, and the gzip header carries no name or time. (The compressed bytes also depend on the zlib that Python links, so compare checksums between builds from the same Python.) Packing needs no Docker and changes no data.

To consume it, download both files from wherever the release is published (the GitHub Release of that version, once Dan has made it), then check the checksum before unpacking:

```bash
sha256sum -c synthetic-cohort-0.3.0.tar.gz.sha256   # macOS: shasum -a 256 -c ...
tar -xzf synthetic-cohort-0.3.0.tar.gz
```

The checksum file is in `sha256sum` format (`<hash>  <file name>`). In Java, compute SHA-256 of the `.tar.gz` (`MessageDigest.getInstance("SHA-256")`) and compare it with the first field. Unpacking gives one folder, `synthetic-cohort-0.3.0/`, holding `bundles/`, `members.json` and `manifest.json`. For each bundle, `manifest.json` lists the sha256 and size under `files`, and `members` has the hash of `members.json`, so a consumer can check the files too. Pin the version, as Python consumers pin a tag: a released version always means the same data.

## Regenerate it (only to change the data)

From a checkout, with Docker running:

```bash
uv run synthetic-cohort generate
```

This downloads the Synthea jar once to `.cache/` and checks its sha256, runs Synthea in a pinned JRE container (no local Java needed), and replaces the bundles, `members.json` and `manifest.json`. A data change is a new version ([ADR 0002](docs/adr/0002-one-shared-cohort-repo.md)).

Used by (each installs a pinned tag, and moves to a new one when it needs to):
- [fhir-over-mcp](https://github.com/djwirz/fhir-over-mcp) (`v0.2.0`): the bundles, as FHIR server data and eval ground truth.
- [coverage-check](https://github.com/djwirz/coverage-check) (`v0.2.0`): `members.json`, the members behind its mock payer and its check batches.
- [late-sync](https://github.com/djwirz/late-sync) (`v0.3.0`): `inhalers.json` and the respiratory patients, as the people its sensor events belong to.
- [respiratory-view](https://github.com/djwirz/respiratory-view) (`v0.2.0`): the synthetic patients it shows.

Synthetic data only: Synthea's output and that one hand-written sentence. No real patient, member or payer data. The SSN-shaped values in the bundles all start with `999`, the reserved range Synthea uses for fake numbers; that range is never issued as a real SSN. Insurer names in the data come from Synthea's built-in payer list; the members, plans and coverage are made up.
