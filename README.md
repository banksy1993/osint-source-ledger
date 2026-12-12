# OSINT Source Ledger

[![Tests](https://github.com/banksy1993/osint-source-ledger/actions/workflows/tests.yml/badge.svg)](https://github.com/banksy1993/osint-source-ledger/actions/workflows/tests.yml)

Keep a reviewable trail from a research claim to its supporting source records. This offline Python tool checks a supplied research ledger, flags stale observations and duplicate URL references, and produces a JSON ledger and readable HTML report.

## Company use case

A small security consultancy can use the ledger while documenting vendor, market, or public-source risk research: record the source, record when it was observed, connect it to a claim, and identify the items that still need analyst review. The report helps a reviewer follow the evidence trail. It does not browse websites or verify that a claim is true.

## Run the example

Python 3.11 or newer is required. No external packages or network access are used.

```sh
python source_ledger.py examples/research.json --as-of 2026-12-12T12:00:00Z --output-dir reports
```

Open `reports/report.html` locally. The same run creates `reports/ledger.json`. Use a new output directory to retain earlier reports; successful runs replace the two output files in the chosen directory.

The included [input](examples/research.json), [JSON output](docs/example-output/ledger.json), and [HTML report](docs/example-output/report.html) are synthetic. Download the HTML file and open it in a browser to view it. No example.com pages were consulted.

The `--as-of` timestamp is required so the same research can be reviewed against the same reference time. Change the age threshold with `--stale-days 14`; the default is 30 days. On Windows, `py -3` can replace `python` if that is how Python is installed.

## Input contract

The JSON document has exactly three top-level fields: `project` (nonempty string), `sources` (array), and `claims` (array). Unknown fields, duplicate JSON keys, nonfinite JSON numbers, and missing fields are rejected. Empty arrays are allowed and do not imply a clean or complete assessment.

Each source requires:

| Field | Meaning |
| --- | --- |
| `id` | Unique nonempty source ID |
| `title` | Nonempty source title |
| `publisher` | Analyst-supplied publisher name |
| `url` | Absolute HTTP(S) reference, without credentials, whitespace, control characters, or backslashes |
| `observed_at` | ISO 8601 timestamp with a timezone |
| `note` | Analyst note; an empty string is allowed |

Each claim requires:

| Field | Meaning |
| --- | --- |
| `id` | Unique nonempty claim ID |
| `text` | Nonempty claim text |
| `source_ids` | Array of existing source IDs; duplicates are rejected and an empty array produces a review flag |
| `confidence` | Analyst-supplied `low`, `medium`, or `high` |
| `verification_status` | Analyst-supplied `unreviewed`, `partially_verified`, `verified`, or `disputed` |

Text fields are trimmed at the edges; source URLs are preserved exactly in `url`, with a separate `normalized_url`. Accepted timestamps use the ISO 8601 subset `YYYY-MM-DDTHH:MM:SS`, optional 1–6 fractional digits, and either `Z` or a `±HH:MM` timezone offset. Timestamps are normalized to UTC and preserve microsecond precision. Sources and claims are sorted by ID. Claims' source references and review flags are also sorted for deterministic output.

## What the flags mean

| Flag | Trigger |
| --- | --- |
| `source_stale` | Observation is strictly older than the supplied day threshold |
| `source_future` | Observation is after `--as-of` |
| `duplicate_url` | Multiple source records share a normalized URL |
| `unsupported_claim` | Claim has no linked sources |
| `unreferenced_source` | Source is not linked to a claim |

At exactly 30 days old with the default threshold, a source remains within the window. One microsecond older is stale. Freshness describes when the analyst observed a source, not when the source was published, whether it is available, or whether it is correct.

URL normalization lowercases the scheme and host and removes the fragment. Paths, explicit ports, query order, repeated query parameters, and percent encoding are preserved. Internationalized hosts must use ASCII punycode. This is conservative duplicate detection, not proof that two sources are equivalent or independent. URLs are displayed as text, never fetched or made clickable in the report.

## Validation and development

```sh
python -m unittest discover -s tests -v
```

Local validation: 30 tests passed on Python 3.12.16. [GitHub Actions](https://github.com/banksy1993/osint-source-ledger/actions/runs/49012912640) passed all 30 tests and sample report generation on Python 3.11, 3.12, and 3.13.

The tests cover schema errors, URL normalization and credential rejection, duplicate keys and IDs, timestamps and exact age boundaries, claim/source relationships, HTML escaping, deterministic output, and CLI behavior that preserves prior reports on invalid input.

## Limits and handling

- Confidence and verification status are analyst labels. Even `verified` is a supplied assertion, not a result of this tool.
- Multiple source records may describe the same publication or copy the same underlying claim. The ledger does not establish independent corroboration, identify disinformation, or calculate trust scores.
- Validation finishes before an output directory is created. Each output file is replaced atomically, but the pair is not a single transaction: a filesystem failure can leave files from different runs. Verify both outputs after any write error.
- The input file cannot be one of the selected output destinations. Output includes the supplied notes and URLs; do not place confidential research, tokens in query strings, or personal data in a public repository. Ignore rules are a convenience, not a privacy guarantee.
- The JSON output is a report with computed fields, not a round-trip input format. Keep the original input to rerun an analysis.

See [methodology](docs/methodology.md) for design choices and [next steps](docs/next_steps.md) for follow-up work. Built with AI assistance and checked with automated tests. This prototype does not claim client deployment or measured business results.
