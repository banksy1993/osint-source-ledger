# Next useful improvements

These are proposed work, not implemented features.

1. Add an optional source-capture manifest with local file hashes. Demonstrate that it detects an altered saved capture without claiming that a hash proves authenticity.
2. Add a ledger-diff command that lists added, removed, and changed records between two input revisions. Preserve IDs so a review can follow the same claim over time.
3. Add explicit reviewer notes and review dates for each claim. Keep those separate from the source observation time.
4. Introduce a documented CSV import format only if it reduces a real user's data-entry effort. Keep the JSON contract as the canonical format and test import round trips.

Before adding automated collection, establish a narrow source scope, collection permissions, retention policy, and a reproducible capture process. The current tool intentionally makes no network requests.
