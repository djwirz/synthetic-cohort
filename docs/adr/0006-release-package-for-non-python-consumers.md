# 6. A release package for consumers that are not Python

Date: 2026-12-27
Status: Accepted

## Context
cohort-api, a Java service, will use the cohort. It can't `uv add` a Python package (ADR 0002 shares the data as a pinned git tag of a Python package), and it shouldn't have to import Python or clone this repository. It needs the files, a way to know they arrived intact, and a name and layout it can rely on.

## Options considered
1. **A `synthetic-cohort pack` command that builds one `.tar.gz` and a `.sha256` file.** Deterministic, so anyone can rebuild it and get the same bytes.
2. **Consumers clone the repository at a tag.** Nothing to build, but it brings the Python tooling and docs along, and the file layout is the source layout, which can change.
3. **A zip.** Familiar to Java, but zip stores timestamps and per-entry extras, so reproducing the bytes takes more care. Java reads `.tar.gz` through common libraries.
4. **Publish to a package index (Maven, PyPI).** Ruled out already: a git tag is enough, and nothing here needs hosting (spec §4, CLAUDE.md).

## Decision
Option 1.
- `uv run synthetic-cohort pack [--out DIR]` (default `dist/`) writes `synthetic-cohort-<version>.tar.gz` and `synthetic-cohort-<version>.tar.gz.sha256`. `<version>` is the package version, which is the tag without the `v`.
- The archive has one top-level folder, `synthetic-cohort-<version>/`, holding `bundles/` (every bundle), `manifest.json` and `members.json`. `inhalers.json` and the generation inputs (`synthea.properties`, the keep filter) are not in it. Adding `inhalers.json` later is a new version of the package layout, so it needs a new ADR.
- The `.sha256` file is in `sha256sum` format: the hash, two spaces, the archive's file name.
- Deterministic: entries sorted (folders first, then bundles by name, then `manifest.json`, then `members.json`); mtime 0, uid and gid 0, empty owner and group names, modes 0644 for files and 0755 for folders; a gzip header with no file name and mtime 0; fixed compression level. A test packs twice and compares bytes, and checks the contents against the manifest.
- Packing only reads the committed files. It changes no bundle, `members.json` or manifest hash, so it is not a data change.
- Building and publishing are separate. The command makes the files; attaching them to a GitHub Release is Dan's step, with the release.

## Why
A consumer gets the same people as the Python consumers, from one pinned file it can verify, with no Python and no repository checkout. Making the bytes reproducible means the published checksum can be checked by rebuilding from the tag.

## Consequences
- The file names and the folder layout are a contract with cohort-api and any other consumer. Changing them is a new ADR and a new version.
- The compressed bytes depend on the zlib that Python links. A rebuild on another machine could differ in the compressed bytes while holding identical contents, so compare the contents, or the published checksum, not a local rebuild's. The test proves identity on one machine only.
- Consumers verify the data itself with `manifest.json`: the hash of each bundle and of `members.json`.
- A released version still always means the same data (spec §6.5); the package for a version is built from that tag.
