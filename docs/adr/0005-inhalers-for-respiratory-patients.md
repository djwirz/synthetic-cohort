# 5. inhalers.json: a controller and a rescue inhaler for each respiratory patient

Date: 2026-12-03
Status: Accepted

## Context
late-sync (a pipeline for synthetic inhaler-sensor events; its spec §5.1 and ADR 0007) needs, for each of the 20 patients in the respiratory run (9 with asthma, 11 with COPD), a controller inhaler and a rescue inhaler a sensor could attach to, with how many puffs make a dose and how many doses a day. The bundles can't say, checked against the committed bundles:
- Only 4 of the 20 have an active prescription for both a controller and a rescue inhaler that is an MDI or dry-powder inhaler. Most rescue prescriptions are albuterol nebulizer solution.
- No inhaler prescription has a usable schedule: they say "Take as needed." or have no dosage.

This repo owns facts about the people (ADR 0002); how a simulated sensor behaves stays in late-sync.

## Options considered
1. **A new file, `inhalers.json`, derived from the bundles and a seed, read with `synthetic_cohort.inhalers()`.** Existing files stay byte-identical.
2. **late-sync assigns them itself.** Nothing changes here, but Respiratory view couldn't share the assignments, and the people would stop telling one story.
3. **Add the fields to `members.json`.** One file less, but it changes that file's hash for Coverage Check and mixes insurance with medication.
4. **Add or edit MedicationRequests in the bundles.** Standard FHIR, but it changes bundle hashes and every consumer's data (ADR 0004 shows the cost, even for one resource).
5. **Compute it in the accessor, with no file.** Nothing to commit, but consumers couldn't pin, hash or diff it.

## Decision
Option 1.
- `inhalers.json` holds `reference_date`, `seed`, a `regimens` table and `inhalers`: one controller and one rescue entry for each patient in the respiratory run (40 entries, ordered by patient id, then role). General-run patients have none. An entry has `patient_id`, `role`, `rxnorm`, `display`, `form` (`mdi` or `dpi`), `puffs_per_dose`, `doses_per_day` and `source`.
- **Product.** From the patient's active MedicationRequests, those whose RxNorm code is in a small catalogue of inhalers a sensor fits (albuterol MDI as rescue; fluticasone MDI, beclomethasone MDI and fluticasone/salmeterol dry-powder inhaler as controller). Nebulizer solutions and suspensions are never candidates. If there are several, the latest `authoredOn` wins, a tie to the lower code. `source` is `synthea`. If there are none, the product is the one in that role's catalogue with the lowest sha256 of the seed, patient id, role and code, and `source` is `assigned`. Hashing, not a random generator, gives the same choice on any Python version (as in ADR 0003).
- **Catalogue codes are only ones already in the bundles**, so every code and display text is Synthea's. The catalogue holds the display text, and a test checks it against the bundles.
- **Regimen** (`puffs_per_dose`, `doses_per_day`) is always assigned, whatever `source` says, because Synthea has no usable dosage. Each product's regimen is from public US prescribing information (`basis: label`) or invented (`basis: invented`), and the `regimens` table in the file says which, product by product. All six have `label`: albuterol HFA, 2 inhalations every 4 to 6 hours as needed; fluticasone propionate HFA, 2 puffs twice daily (the label doses in micrograms, and 2 puffs is within its range for both strengths); beclomethasone breath-actuated, 1 inhalation twice daily; fluticasone/salmeterol Diskus, 1 inhalation twice daily. These come from recalled public labels and were not re-read against DailyMed when this was written.
- **Rescue `doses_per_day` is `null`.** It is as-needed. How often a patient uses it is the simulator's business, not a fact about the person.
- Left out because slice 1 of late-sync doesn't need it: canister size, doses remaining, time of day, sensor ids, nebulizers.
- `inhalers.json` is derived from the committed bundles alone, so a test can rebuild it without Docker and compare. `generate` writes it after `members.json`, and `manifest.json` gains an `inhalers` entry (seed, counts by role and source, sha256).
- Bundles and `members.json` stay byte-identical to `v0.2.0`, and a test pins their hashes.
- Released as **`v0.3.0`**. late-sync's spec says `v0.2.0`, but that tag is the released hand-written-text version and tags don't move.

## Why
It gives late-sync (and later Respiratory view) one pinned set of facts about who uses which inhaler, marked as Synthea's or assigned, without changing anything an existing consumer holds. Using only codes Synthea already produced means no code is recalled from memory.

## Consequences
- 17 of 20 controllers and 5 of 20 rescue inhalers are Synthea's choice; 3 controllers and 15 rescue inhalers are assigned. A patient's bundle can show a nebulizer, while `inhalers.json` gives them an MDI rescue inhaler. Consumers that show both should say which is which.
- The assigned inhalers are not in the FHIR bundles, so a consumer's FHIR output has to carry them.
- Every controller is twice daily, since every catalogue product's label is. A once-daily controller needs a code that isn't in the cohort, and a new ADR.
- Changing the catalogue, seed or regimens is a new version of the data.
- Existing consumers lose nothing and need no change. They move to `v0.3.0` when they want the file.
