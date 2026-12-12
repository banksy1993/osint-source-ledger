# Methodology and design choices

The ledger separates three things that often get mixed together: a source reference, an analyst's claim, and the analyst's assessment of that claim. Source records capture provenance metadata; claim records link to sources by ID; confidence and verification status remain explicit analyst inputs.

## Review process

1. Define the research question and scope outside the tool.
2. Record a source URL, title, publisher, observation time, and relevant notes.
3. Record a precise claim and connect it to the source IDs supporting it. Use an empty list when support has not yet been recorded.
4. Assign confidence and verification status according to the team's own review process. This tool supplies no universal confidence rubric.
5. Run the ledger with an explicit reference time and review window.
6. Review all flags, check the underlying sources independently, and document changes in the input file before rerunning.

No network calls are made. All examples are fictional records using example.com, so a reader can reproduce the report without contacting a real subject.

## Why time is explicit

An implicit current time makes yesterday's output difficult to reproduce. `--as-of` makes the review context part of the output. Time comparisons use timezone-aware UTC datetimes, including fractional seconds. A future observation is reported separately rather than being treated as unusually fresh. The source is stale only if its observation age exceeds the threshold; there is no rounding to calendar dates.

## Why URL normalization is limited

Scheme and DNS host casing do not distinguish these references, and fragments commonly identify portions of the same retrieved page. The normalizer lowercases the scheme and host and drops fragments for duplicate warnings. It preserves the supplied URL alongside that normalized value.

It does not sort query parameters, discard tracking-like parameters, remove default ports, rewrite percent encoding, resolve redirects, remove trailing slashes, fetch canonical links, or equate HTTP with HTTPS. Those operations can change the resource or require network knowledge. Fragment removal can group distinct client-side application routes; treat a duplicate warning as a prompt for review.

The URL checks enforce the documented input format, not an allowlist of safe destinations. Private-network addresses can appear as strings; none is visited. ASCII/punycode host input avoids silently rewriting internationalized domains. The report escapes all supplied text and deliberately displays references without hyperlinks or remote assets.

## Why labels are preserved

A claim with no sources may still be labeled `verified` by its author. The program keeps that label and adds an `unsupported_claim` flag, making the inconsistency visible rather than inventing a different conclusion. Multiple URLs or publishers can repeat one original claim, and a source can be stale while still accurately describing a historical event. Those judgments require an analyst.

## Reproducibility and failure behavior

The program sorts sources, claims, references, and warnings. It does not add a generation timestamp or random identifier. Repeat runs of the same valid input, reference time, and threshold produce the same file bytes. String fields are trimmed except URLs, which retain their original spelling. JSON duplicate keys and unknown fields are errors to make mistaken input visible.

Input validation completes before outputs are written. Temporary files are written within the destination directory and individually replaced. A disk or permission failure between replacements can leave a mixed report pair. There is no locking for simultaneous runs into the same directory; use distinct destinations. Do not use this prototype as a records retention or chain-of-custody system: it does not preserve source captures, cryptographic hashes, reviewer identity, or an immutable audit log.
