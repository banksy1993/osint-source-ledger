import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from source_ledger import ValidationError, build_ledger, load_json, normalize_url, render_html, write_outputs

ROOT = Path(__file__).resolve().parents[1]
AS_OF = "2026-12-12T12:00:00Z"


def sample():
    return {"project": "Synthetic research", "sources": [
        {"id": "S1", "title": "Example source", "publisher": "Example", "url": "https://example.com/research", "observed_at": "2026-12-01T10:00:00Z", "note": "Synthetic"}
    ], "claims": [{"id": "C1", "text": "Sample claim", "source_ids": ["S1"], "confidence": "low", "verification_status": "unreviewed"}]}


class LedgerTests(unittest.TestCase):
    def build(self, data=None, **kwargs):
        return build_ledger(sample() if data is None else data, as_of=AS_OF, **kwargs)

    def test_valid_ledger_maps_claim_and_preserves_labels(self):
        ledger = self.build()
        self.assertEqual(ledger["claims"][0]["source_ids"], ["S1"])
        self.assertEqual(ledger["claims"][0]["confidence"], "low")
        self.assertEqual(ledger["summary"]["warning_count"], 0)

    def test_schema_rejects_missing_and_unknown_fields(self):
        for location in [lambda d: d, lambda d: d["sources"][0], lambda d: d["claims"][0]]:
            for mutation in ["extra", "missing"]:
                data = sample()
                obj = location(data)
                if mutation == "extra":
                    obj["unexpected"] = "value"
                else:
                    obj.pop(next(iter(obj)))
                with self.subTest(mutation=mutation), self.assertRaises(ValidationError):
                    self.build(data)

    def test_input_types_and_empty_values(self):
        for invalid in [None, [], "bad", True]:
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                build_ledger(invalid, as_of=AS_OF)
        for key in ["sources", "claims"]:
            data = sample()
            data[key] = {}
            with self.assertRaises(ValidationError):
                self.build(data)
        data = sample()
        data["project"] = " "
        with self.assertRaises(ValidationError):
            self.build(data)

    def test_duplicate_ids_after_trim_rejected(self):
        for key in ["sources", "claims"]:
            data = sample()
            extra = copy.deepcopy(data[key][0])
            extra["id"] += " "
            data[key].append(extra)
            with self.assertRaises(ValidationError):
                self.build(data)

    def test_unknown_and_duplicate_claim_source_refs(self):
        for refs in [["absent"], ["S1", "S1"], "S1", [5]]:
            data = sample()
            data["claims"][0]["source_ids"] = refs
            with self.subTest(refs=refs), self.assertRaises(ValidationError):
                self.build(data)

    def test_empty_claim_sources_flagged_not_claimed_false(self):
        data = sample()
        data["claims"][0]["source_ids"] = []
        data["claims"][0]["verification_status"] = "verified"
        ledger = self.build(data)
        self.assertEqual(ledger["claims"][0]["verification_status"], "verified")
        self.assertEqual({w["code"] for w in ledger["warnings"]}, {"unsupported_claim", "unreferenced_source"})

    def test_confidence_and_verification_enums(self):
        for key in ["confidence", "verification_status"]:
            data = sample()
            data["claims"][0][key] = "unknown"
            with self.assertRaises(ValidationError):
                self.build(data)

    def test_timezone_required_for_observation_and_as_of(self):
        data = sample()
        for bad in ["2026-12-01", "2026-12-01T10:00:00", "not-a-time"]:
            data["sources"][0]["observed_at"] = bad
            with self.assertRaises(ValidationError):
                self.build(data)
            with self.assertRaises(ValidationError):
                build_ledger(sample(), as_of=bad)

    def test_timezone_normalization_and_fractional_precision(self):
        data = sample()
        data["sources"][0]["observed_at"] = "2026-12-01T02:00:00.000001-08:00"
        self.assertEqual(self.build(data)["sources"][0]["observed_at"], "2026-12-01T10:00:00.000001Z")

    def test_timestamp_subset_rejects_malformed_offsets_and_precision_loss(self):
        for bad in ["2026-12-12T10:00:00+00:99", "2026-12-12X10:00:00Z", "2026-12-12T10:00:00+24:00", "2026-12-12T10:00:00.1234567Z", "2026-12-12T10:00Z", "2026-13-12T10:00:00Z"]:
            data = sample()
            data["sources"][0]["observed_at"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                self.build(data)

    def test_exact_stale_boundary_and_just_over(self):
        for observed, expected in [("2026-11-12T12:00:00Z", "within_window"), ("2026-11-12T11:59:59.999999Z", "stale")]:
            data = sample()
            data["sources"][0]["observed_at"] = observed
            self.assertEqual(self.build(data)["sources"][0]["freshness"], expected)

    def test_future_and_exact_as_of(self):
        for observed, expected in [(AS_OF, "within_window"), ("2026-12-12T12:00:00.000001Z", "future")]:
            data = sample()
            data["sources"][0]["observed_at"] = observed
            self.assertEqual(self.build(data)["sources"][0]["freshness"], expected)

    def test_stale_days_zero_and_invalid(self):
        self.assertEqual(self.build(stale_days=0)["sources"][0]["freshness"], "stale")
        for bad in [-1, 36501, True, 0.5, "30"]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                self.build(stale_days=bad)

    def test_safe_url_normalization_preserves_path_query_port(self):
        url = "HTTPS://EXAMPLE.COM:0443/Mixed/%2F?b=2&a=1&a=3#anchor"
        self.assertEqual(normalize_url(url), "https://example.com:0443/Mixed/%2F?b=2&a=1&a=3")

    def test_url_query_variants_not_deduplicated(self):
        data = sample()
        data["sources"].append({**data["sources"][0], "id": "S2", "url": "https://example.com/research?version=2"})
        self.assertNotIn("duplicate_url", {w["code"] for w in self.build(data)["warnings"]})

    def test_case_and_fragment_duplicate_warning(self):
        data = sample()
        data["sources"].append({**data["sources"][0], "id": "S2", "url": "HTTPS://EXAMPLE.COM/research#section"})
        warning = [w for w in self.build(data)["warnings"] if w["code"] == "duplicate_url"]
        self.assertEqual(warning[0]["ids"], ["S1", "S2"])

    def test_invalid_or_credential_urls(self):
        for url in ["javascript:alert(1)", "ftp://example.com/a", "https:///nohost", "https://u:p@example.com", "https://example.com:99999", "https://example.com:", "https://bad host/a", "https://example.com\n/a", "https://example.com\\evil", "https://exa_mple.com", "https://[::1]evil", "https://%65xample.com", "https://éxample.com"]:
            with self.subTest(url=url), self.assertRaises(ValidationError):
                normalize_url(url)

    def test_ipv6_and_punycode_supported(self):
        self.assertEqual(normalize_url("https://[2001:DB8::1]:443/a#b"), "https://[2001:db8::1]:443/a")
        self.assertEqual(normalize_url("https://XN--EXAMPLE-9D0B.COM/a"), "https://xn--example-9d0b.com/a")

    def test_empty_ledger_has_no_security_assurance(self):
        ledger = self.build({"project": "Empty", "sources": [], "claims": []})
        self.assertEqual(ledger["summary"]["source_count"], 0)
        html = render_html(ledger)
        self.assertIn("No sources supplied", html)
        self.assertIn("does not verify the research", html)

    def test_html_escapes_all_user_text_and_no_clickable_urls(self):
        data = sample()
        payload = '<script>alert("x")</script>'
        data["project"] = payload
        data["sources"][0]["note"] = payload
        data["claims"][0]["text"] = payload
        data["sources"][0]["url"] = 'https://example.com/?q=<img/onerror="alert(1)">'
        html = render_html(self.build(data))
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img/", html)
        self.assertNotIn("href=", html)
        self.assertIn("&lt;script&gt;", html)

    def test_input_order_does_not_change_output(self):
        data = json.loads((ROOT / "examples/research.json").read_text())
        before = self.build(data)
        data["sources"].reverse()
        data["claims"].reverse()
        for claim in data["claims"]:
            claim["source_ids"].reverse()
        self.assertEqual(before, self.build(data))
        self.assertEqual(render_html(before), render_html(self.build(data)))

    def test_input_not_mutated(self):
        data = sample()
        before = copy.deepcopy(data)
        self.build(data)
        self.assertEqual(before, data)

    def test_json_rejects_duplicate_keys_and_nonfinite_constants(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.json"
            for content in ['{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}', '{broken']:
                path.write_text(content)
                with self.assertRaises(ValidationError):
                    load_json(path)

    def test_cli_handles_oversized_integer_and_deep_json(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.json"
            for content in ['[' + '9' * 5000 + ']', '[' * 2000 + '0' + ']' * 2000]:
                path.write_text(content)
                result = subprocess.run([sys.executable, str(ROOT / "source_ledger.py"), str(path), "--as-of", AS_OF, "--output-dir", str(Path(temp) / "reports")], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse((Path(temp) / "reports").exists())

    def test_output_determinism_and_no_temp_files_left(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            write_outputs(self.build(), path)
            before = {p.name: p.read_bytes() for p in path.iterdir()}
            write_outputs(self.build(), path)
            self.assertEqual(before, {p.name: p.read_bytes() for p in path.iterdir()})
            self.assertEqual(set(before), {"ledger.json", "report.html"})

    def test_cli_success(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run([sys.executable, str(ROOT / "source_ledger.py"), str(ROOT / "examples/research.json"), "--as-of", AS_OF, "--output-dir", temp], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads((Path(temp) / "ledger.json").read_text())["summary"]["source_count"], 4)

    def test_cli_validation_failure_preserves_existing_and_creates_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source = base / "input.json"
            source.write_text('{"unexpected":true}')
            output = base / "existing"
            output.mkdir()
            (output / "ledger.json").write_text("previous")
            for destination in [output, base / "new"]:
                result = subprocess.run([sys.executable, str(ROOT / "source_ledger.py"), str(source), "--as-of", AS_OF, "--output-dir", str(destination)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Error:", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
            self.assertEqual((output / "ledger.json").read_text(), "previous")
            self.assertFalse((base / "new").exists())

    def test_cli_requires_as_of_and_handles_missing_file(self):
        for args in [[str(ROOT / "examples/research.json")], ["missing.json", "--as-of", AS_OF]]:
            result = subprocess.run([sys.executable, str(ROOT / "source_ledger.py"), *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)

    def test_surrogates_rejected_before_writing(self):
        data = sample()
        data["project"] = "bad\ud800"
        with self.assertRaises(ValidationError):
            self.build(data)
        with self.assertRaises(ValidationError):
            normalize_url("https://example.com/\ud800")

    def test_cli_refuses_to_overwrite_input(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "ledger.json"
            source.write_text(json.dumps(sample()))
            before = source.read_bytes()
            result = subprocess.run([sys.executable, str(ROOT / "source_ledger.py"), str(source), "--as-of", AS_OF, "--output-dir", temp], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(source.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
