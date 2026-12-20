"""Offline tests for the Encoding Workbench (enc702, src/utility/encoding_tool.py)."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.utility import encoding_tool as enc  # noqa: E402

TOOL = ROOT / "src/utility/encoding_tool.py"
WRAPPER = ROOT / "src/functions/enc702.sh"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
OFFLINE_ENV = {**os.environ, "TERM": "dumb", "http_proxy": "http://127.0.0.1:9",
               "https_proxy": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9",
               "HTTPS_PROXY": "http://127.0.0.1:9", "no_proxy": "", "NO_PROXY": ""}
CODEC_KEYS = {"codec", "command", "input_bytes", "limits", "notes", "output_bytes", "result",
              "result_encoding", "schema_version", "source", "tool", "written_to"}
IDENTIFY_KEYS = {"candidates", "command", "input_bytes", "limits", "notes", "schema_version",
                 "source", "tool"}
CANDIDATE_KEYS = {"confidence", "decoded_bytes", "decoded_is_text", "encoding", "preview",
                  "reasons"}
JWT_KEYS = {"claims", "command", "duplicate_keys", "evaluated_at", "flags", "header", "limits",
            "schema_version", "signature_present", "source", "times_utc", "tool",
            "verified", "warning"}
NOW = 1_700_000_000
SIGNATURE = "U0VDUkVUU0lHTkFUVVJFdmFsdWU"


def run(*args: str, input_text: str | bytes | None = None, cwd: Path | None = None):
    binary = isinstance(input_text, bytes)
    return subprocess.run([sys.executable, str(TOOL), *args], cwd=cwd, capture_output=True,
                          text=not binary, timeout=60, env=OFFLINE_ENV,
                          input=input_text,
                          stdin=subprocess.DEVNULL if input_text is None else None,
                          check=False)


def run_json(*args: str, input_text: str | None = None) -> tuple[int, dict]:
    result = run(*args, "--json", input_text=input_text)
    return result.returncode, json.loads(result.stdout)


def segment(value: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()


def token(header: dict, claims: dict, signature: str = SIGNATURE) -> str:
    return f"{segment(header)}.{segment(claims)}.{signature}"


def flag_ids(report: dict) -> list[str]:
    return [flag["id"] for flag in report["flags"]]


class TempDirTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.dir = Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()


class EncodeDecodeTests(TempDirTest):
    CASES = {
        "base64": ("hello world", "aGVsbG8gd29ybGQ="),
        "base64url": ("hi?>", "aGk_Pg=="),
        "base32": ("hello", "NBSWY3DP"),
        "hex": ("hello", "68656c6c6f"),
        "url": ("a b&c/é", "a%20b%26c%2F%C3%A9"),
        "html": ('<a href="x">&\'', "&lt;a href=&quot;x&quot;&gt;&amp;&#x27;"),
    }

    def test_encode_and_decode_every_codec(self):
        for codec, (plain, encoded) in self.CASES.items():
            with self.subTest(codec=codec):
                result = run("encode", "--codec", codec, plain)
                self.assertEqual((result.returncode, result.stdout), (0, encoded + "\n"))
                result = run("decode", "-c", codec, encoded)
                self.assertEqual((result.returncode, result.stdout), (0, plain + "\n"))

    def test_round_trip_of_binary_data_via_python_api(self):
        data = bytes(range(256))
        for codec in ("base64", "base64url", "base32", "hex", "url"):
            with self.subTest(codec=codec):
                self.assertEqual(enc.decode_text(enc.encode_bytes(data, codec), codec), data)

    def test_no_padding_option(self):
        self.assertEqual(run("encode", "-c", "base64url", "--no-padding", "hi?>").stdout,
                         "aGk_Pg\n")
        self.assertEqual(run("encode", "-c", "base32", "--no-padding", "hi").stdout,
                         "NBUQ\n")
        self.assertEqual(run("encode", "-c", "hex", "--no-padding", "hi").stdout, "6869\n")
        result = run("decode", "-c", "base64", "--no-padding", "aGk=")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--no-padding applies to encode only", result.stderr)

    def test_lenient_padding_and_whitespace_on_decode(self):
        self.assertEqual(run("decode", "-c", "base64", "aGVsbG8").stdout, "hello\n")
        self.assertEqual(run("decode", "-c", "base64", "aGVs\nbG8=\n").stdout, "hello\n")
        self.assertEqual(run("decode", "-c", "base32", "nbswy3dp").stdout, "hello\n")
        self.assertEqual(run("decode", "-c", "hex", "0x68 65").stdout, "he\n")

    def test_stdin_and_file_input(self):
        result = run("encode", "-c", "hex", "-", input_text="ab\n")
        self.assertEqual(result.stdout, "61620a\n")
        source = self.dir / "in.txt"
        source.write_bytes(b"\x00\xff")
        code, report = run_json("encode", "-c", "base64", "--file", str(source))
        self.assertEqual((code, report["result"], report["source"]), (0, "AP8=", "file"))
        code, report = run_json("decode", "-c", "url", "-", input_text="a%20b")
        self.assertEqual((report["result"], report["source"]), ("a b", "stdin"))

    def test_binary_decode_is_shown_as_hex_with_note(self):
        result = run("decode", "-c", "base64", "/wA=")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "ff00\n")
        self.assertIn("not valid UTF-8; shown as hex", result.stderr)
        code, report = run_json("decode", "-c", "base64", "/wA=")
        self.assertEqual((report["result"], report["result_encoding"]), ("ff00", "hex"))
        self.assertEqual(set(report), CODEC_KEYS)

    def test_control_characters_in_decoded_text_are_neutralised(self):
        payload = "\x1b]0;owned\x07\x1b[2Jtext\rmore"
        encoded = base64.b64encode(payload.encode()).decode()
        result = run("decode", "-c", "base64", encoded)
        self.assertNotIn("\x1b", result.stdout)
        self.assertIn("text\\x0dmore", result.stdout)
        self.assertIn("control characters", result.stderr)
        code, report = run_json("decode", "-c", "base64", encoded)
        self.assertEqual(report["result"], payload)

    def test_decode_errors_are_clean(self):
        cases = [
            ("base64", "a$b", "unexpected character"),
            ("base64", "aGVsbG8gd", "wrong length"),
            ("base64", "aGk=a", "invalid base64"),
            ("base64", "aGk_", "unexpected character"),
            ("base64url", "aGk+", "unexpected character"),
            ("base32", "NBSW1", "unexpected character"),
            ("base32", "NBSWY3=", "incorrect padding"),
            ("base32", "NBS", "invalid base32"),
            ("hex", "abc", "odd number"),
            ("hex", "zz", "only 0-9"),
            ("url", "%zz", "two hex digits"),
            ("url", "100%", "two hex digits"),
        ]
        for codec, text, message in cases:
            with self.subTest(codec=codec, text=text):
                result = run("decode", "-c", codec, text)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertTrue(result.stderr.startswith("Error: "), result.stderr)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_input_errors(self):
        big = self.dir / "big"
        big.write_bytes(b"a" * (enc.MAX_INPUT_BYTES + 1))
        os.symlink("big", self.dir / "link")
        (self.dir / "bad.bin").write_bytes(b"\xff\xfe")
        cases = [
            (("encode", "-c", "hex"), None, "no input"),
            (("encode", "-c", "hex", "x", "--file", str(big)), None, "not both"),
            (("encode", "-c", "hex", "--file", str(big)), None, "1 MiB limit"),
            (("encode", "-c", "hex", "--file", str(self.dir / "link")), None, "symlink"),
            (("encode", "-c", "hex", "--file", str(self.dir / "nope")), None, "does not exist"),
            (("encode", "-c", "hex", "--file", str(self.dir)), None, "regular file"),
            (("encode", "-c", "hex", "-"), "a" * (enc.MAX_INPUT_BYTES + 1), "1 MiB limit"),
            (("encode", "-c", "html", "--file", str(self.dir / "bad.bin")), None, "UTF-8"),
            (("decode", "-c", "hex", "--file", str(self.dir / "bad.bin")), None, "UTF-8"),
            (("encode", "-c", "hex", "--force", "x"), None, "--force applies only"),
            (("encode", "-c", "rot13", "x"), None, "invalid choice"),
            (("encode", "x"), None, "--codec"),
            ((), None, "choose a command"),
            (("--format", "text", "encode", "-c", "hex", "--json", "x"), None, None),
            (("--json", "encode", "-c", "hex", "--format", "text", "x"), None,
             "conflicting output formats"),
        ]
        for args, stdin_text, message in cases:
            with self.subTest(args=args):
                result = run(*args, input_text=stdin_text)
                if message is None:
                    self.assertEqual(result.returncode, 0)
                    continue
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_input_exactly_at_limit_is_accepted(self):
        source = self.dir / "edge"
        source.write_bytes(b"a" * enc.MAX_INPUT_BYTES)
        code, report = run_json("encode", "-c", "hex", "--file", str(source))
        self.assertEqual((code, report["input_bytes"]), (0, enc.MAX_INPUT_BYTES))
        self.assertEqual(report["limits"], {"max_input_bytes": enc.MAX_INPUT_BYTES})

    def test_json_flag_works_before_or_after_the_command(self):
        before = run("--json", "encode", "-c", "hex", "hi").stdout
        after = run("encode", "-c", "hex", "hi", "--json").stdout
        self.assertEqual(before, after)
        keys = list(json.loads(before))
        self.assertEqual(keys, sorted(keys))


class OutputFileTests(TempDirTest):
    def test_output_is_created_private_and_not_overwritten(self):
        target = self.dir / "out.bin"
        result = run("decode", "-c", "base64", "/wA=", "--output", str(target))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Wrote 2 byte(s)", result.stdout)
        self.assertEqual(target.read_bytes(), b"\xff\x00")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        result = run("decode", "-c", "base64", "aGk=", "--output", str(target))
        self.assertEqual(result.returncode, 2)
        self.assertIn("use --force", result.stderr)
        self.assertEqual(target.read_bytes(), b"\xff\x00")
        result = run("decode", "-c", "base64", "aGk=", "--output", str(target), "--force")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(target.read_bytes(), b"hi")

    def test_force_replaces_a_readable_file_with_a_private_one(self):
        target = self.dir / "out.bin"
        target.write_text("old")
        target.chmod(0o644)
        result = run("decode", "-c", "hex", "41", "--output", str(target), "--force")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("(mode 0600)", result.stdout)
        self.assertEqual(target.read_bytes(), b"A")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["out.bin"])

    def test_output_refuses_symlinks_and_directories(self):
        victim = self.dir / "victim"
        victim.write_text("keep")
        os.symlink(victim, self.dir / "link")
        result = run("encode", "-c", "hex", "x", "--output", str(self.dir / "link"), "--force")
        self.assertEqual(result.returncode, 2)
        self.assertIn("symlink", result.stderr)
        self.assertEqual(victim.read_text(), "keep")
        result = run("encode", "-c", "hex", "x", "--output", str(self.dir), "--force")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not a regular file", result.stderr)

    def test_output_json_report(self):
        target = self.dir / "enc.txt"
        code, report = run_json("encode", "-c", "base64", "hi", "--output", str(target))
        self.assertEqual((code, report["result"], report["written_to"]), (0, None, str(target)))
        self.assertEqual(target.read_text(), "aGk=")
        self.assertEqual(set(report), CODEC_KEYS)


class IdentifyTests(unittest.TestCase):
    def encodings(self, text: str) -> dict[str, dict]:
        return {item["encoding"]: item for item in enc.identify(text)}

    def test_base64_text(self):
        found = self.encodings("aGVsbG8gd29ybGQ=")
        self.assertEqual(found["base64"]["confidence"], "high")
        self.assertEqual(found["base64"]["preview"], "hello world")
        self.assertIn("decodes to printable UTF-8 text", found["base64"]["reasons"])

    def test_base64url_with_url_alphabet(self):
        found = self.encodings("aGk_Pg")
        self.assertIn("base64url", found)
        self.assertNotIn("base64", found)
        self.assertIn("contains - or _", found["base64url"]["reasons"])

    def test_hex_digest_length(self):
        found = self.encodings("d41d8cd98f00b204e9800998ecf8427e")
        self.assertEqual(found["hex"]["confidence"], "high")
        self.assertIn("length matches a MD5 digest", found["hex"]["reasons"])
        self.assertEqual(found["hex"]["decoded_bytes"], 16)

    def test_base32_url_and_html(self):
        self.assertEqual(self.encodings("NBSWY3DPEE======")["base32"]["confidence"], "high")
        url = self.encodings("name%3Dvalue%26x%3D1")["url"]
        self.assertEqual((url["confidence"], url["preview"]), ("high", "name=value&x=1"))
        self.assertIn("3 valid percent-escape(s)", url["reasons"])
        html_found = self.encodings("&lt;b&gt;")["html"]
        self.assertEqual(html_found["preview"], "<b>")

    def test_jwt_is_recognised_without_showing_signature(self):
        value = token({"alg": "HS256", "typ": "JWT"}, {"sub": "x"})
        found = enc.identify(value)
        self.assertEqual([item["encoding"] for item in found], ["jwt"])
        self.assertIn("header is a JSON object with alg=HS256", found[0]["reasons"])
        result = run("identify", value)
        self.assertNotIn(SIGNATURE, result.stdout)

    def test_no_candidate_and_non_text_input(self):
        code, report = run_json("identify", "plain words here!")
        self.assertEqual((code, report["candidates"]), (0, []))
        self.assertIn("no plausible encoding found", report["notes"])
        self.assertEqual(set(report), IDENTIFY_KEYS)
        result = run("identify", "-", input_text=b"\xff\xfe\x00")
        self.assertEqual(result.returncode, 0)
        self.assertIn(b"not valid UTF-8", result.stdout)
        self.assertEqual(enc.identify("   "), [])

    def test_invalid_percent_is_not_url_encoded(self):
        self.assertNotIn("url", self.encodings("100% sure %41"))

    def test_candidates_are_sorted_and_schema_is_stable(self):
        code, report = run_json("identify", "deadbeef")
        self.assertEqual(code, 0)
        order = {"high": 0, "medium": 1, "low": 2}
        ranks = [(order[c["confidence"]], c["encoding"]) for c in report["candidates"]]
        self.assertEqual(ranks, sorted(ranks))
        for item in report["candidates"]:
            self.assertEqual(set(item), CANDIDATE_KEYS)

    def test_text_output(self):
        result = run("identify", "aGVsbG8gd29ybGQ=")
        self.assertEqual(result.returncode, 0)
        self.assertIn("- base64 (high confidence)", result.stdout)
        self.assertIn("preview: hello world", result.stdout)
        self.assertIn("These are guesses", result.stdout)


class JwtTests(TempDirTest):
    def inspect(self, header: dict, claims: dict, signature: str = SIGNATURE,
                now: int = NOW) -> tuple[int, dict]:
        return run_json("jwt", "--now", str(now), token(header, claims, signature))

    def test_clean_token_exit_zero(self):
        code, report = self.inspect({"alg": "HS256", "typ": "JWT"},
                                    {"sub": "u", "iat": NOW - 10, "exp": NOW + 3600})
        self.assertEqual((code, report["flags"]), (0, []))
        self.assertFalse(report["verified"])
        self.assertEqual(report["claims"]["sub"], "u")
        self.assertEqual(report["times_utc"]["exp"], "2023-11-14T23:13:20Z")
        self.assertEqual(set(report), JWT_KEYS)
        self.assertTrue(report["signature_present"])

    def test_duplicate_claims_and_header_keys_are_flagged(self):
        header = '{"alg":"HS256","alg":"none"}'
        claims = '{"exp":4000000000,"sub":"u","exp":1}'
        raw = ".".join(base64.urlsafe_b64encode(part.encode()).rstrip(b"=").decode()
                       for part in (header, claims)) + "." + SIGNATURE
        code, report = run_json("jwt", "--now", str(NOW), raw)
        self.assertEqual(code, 1)
        self.assertIn("duplicate_claim", flag_ids(report))
        self.assertIn("duplicate_header_key", flag_ids(report))
        self.assertEqual(report["duplicate_keys"],
                         {"header": [{"key": "alg", "values": ["HS256", "none"]}],
                          "claims": [{"key": "exp", "values": [4000000000, 1]}]})
        message = next(f["message"] for f in report["flags"] if f["id"] == "duplicate_claim")
        self.assertIn("4000000000, 1", message)
        result = run("jwt", "--now", str(NOW), raw)
        self.assertIn("[MEDIUM] duplicate_claim: claim 'exp' appears 2 times", result.stdout)

    def test_lone_surrogate_in_a_segment_does_not_crash_text_output(self):
        raw = (base64.urlsafe_b64encode(b'{"alg":"RS\\ud800"}').rstrip(b"=").decode()
               + "." + segment({"exp": NOW + 60}) + "." + SIGNATURE)
        for command in ("jwt", "identify"):
            result = run(command, raw)
            self.assertIn(result.returncode, (0, 1), result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("\\ud800", result.stdout)


        value = token({"alg": "HS256"}, {"exp": NOW + 60})
        for args in (("jwt", value), ("jwt", value, "--json")):
            result = run(*args, "--now", str(NOW))
            self.assertNotIn(SIGNATURE, result.stdout + result.stderr)
            self.assertNotIn(value, result.stdout + result.stderr)
        text = run("jwt", "--now", str(NOW), value).stdout
        self.assertIn("NOT verified", text)
        self.assertIn("sensitive", text)
        self.assertIn("Signature: present (not shown, not verified)", text)

    def test_alg_none_is_high(self):
        code, report = self.inspect({"alg": "none"}, {"exp": NOW + 60}, signature="")
        self.assertEqual(code, 1)
        self.assertEqual(report["flags"][0]["severity"], "high")
        self.assertEqual(flag_ids(report), ["alg_none"])
        code, report = self.inspect({"alg": "NoNe"}, {"exp": NOW + 60}, signature="")
        self.assertIn("alg_none", flag_ids(report))

    def test_time_claim_flags(self):
        cases = [
            ({"sub": "u"}, ["missing_exp"], 1),
            ({"exp": NOW - 1}, ["expired"], 1),
            ({"exp": "tomorrow"}, ["invalid_exp"], 1),
            ({"exp": NOW + 60, "nbf": NOW + 3600}, ["nbf_in_future"], 0),
            ({"exp": NOW + 60, "nbf": NOW + 30}, [], 0),
            ({"exp": NOW + 7200, "iat": NOW + 3600}, ["iat_in_future"], 1),
            ({"exp": NOW + 31 * 86400, "iat": NOW}, ["long_lifetime"], 1),
            ({"exp": NOW + 29 * 86400, "iat": NOW - 2 * 86400}, ["long_lifetime"], 1),
            ({"exp": NOW + 29 * 86400, "iat": NOW}, [], 0),
            ({"exp": NOW + 40 * 86400}, ["long_lifetime"], 1),
            ({"exp": NOW + 60, "iat": "x", "nbf": True}, ["invalid_iat", "invalid_nbf"], 0),
        ]
        for claims, expected, exit_code in cases:
            with self.subTest(claims=claims):
                code, report = self.inspect({"alg": "HS256"}, claims)
                self.assertEqual(flag_ids(report), expected)
                self.assertEqual(code, exit_code)

    def test_missing_kid_with_asymmetric_alg_is_info(self):
        for alg in ("RS256", "PS384", "ES512", "EdDSA"):
            with self.subTest(alg=alg):
                code, report = self.inspect({"alg": alg}, {"exp": NOW + 60})
                self.assertEqual((code, flag_ids(report)), (0, ["missing_kid"]))
                self.assertEqual(report["flags"][0]["severity"], "info")
        code, report = self.inspect({"alg": "RS256", "kid": "k1"}, {"exp": NOW + 60})
        self.assertEqual(report["flags"], [])
        code, report = self.inspect({"alg": "HS256"}, {"exp": NOW + 60})
        self.assertEqual(report["flags"], [])

    def test_missing_alg_and_empty_signature(self):
        code, report = self.inspect({"typ": "JWT"}, {"exp": NOW + 60})
        self.assertEqual((code, flag_ids(report)), (1, ["missing_alg"]))
        code, report = self.inspect({"alg": "HS256"}, {"exp": NOW + 60}, signature="")
        self.assertEqual((code, flag_ids(report)), (1, ["empty_signature"]))
        self.assertFalse(report["signature_present"])

    def test_flags_are_sorted_by_severity(self):
        code, report = self.inspect({"alg": "none"}, {"nbf": NOW + 3600}, signature="")
        self.assertEqual(code, 1)
        self.assertEqual([f["severity"] for f in report["flags"]], ["high", "medium", "low"])
        for flag in report["flags"]:
            self.assertEqual(set(flag), {"id", "message", "severity"})

    def test_input_sources_and_bearer_prefix(self):
        value = token({"alg": "HS256"}, {"exp": NOW + 60})
        path = self.dir / "token.txt"
        path.write_text(value + "\n")
        for args, stdin_text in ((("--file", str(path)), None), (("-",), f"Bearer {value}\n")):
            with self.subTest(args=args):
                result = run("jwt", "--now", str(NOW), *args, "--json", input_text=stdin_text)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["claims"], {"exp": NOW + 60})

    def test_invalid_tokens_exit_two(self):
        good = segment({"alg": "HS256"})

        def raw(data: bytes) -> str:
            return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

        cases = [
            ("a.b", "3 dot-separated segments"),
            ("a.b.c.d.e", "encrypted JWE"),
            (f"{good}.!!!.sig", "not unpadded base64url"),
            (f"{segment([1])}.{segment({})}.sig", "header is not a JSON object"),
            (f"{good}.{segment([1, 2])}.sig", "claims are not a JSON object"),
            (f"{good}.{raw(b'not json')}.s", "not valid JSON"),
            (f"{good}.{raw(b'{1: 2}')}.s", "not valid JSON"),
            (good + "." + raw(b'{"exp": 1e999}') + ".s", "not valid JSON"),
            (good + "." + raw(b'{"exp": NaN}') + ".s", "not valid JSON"),
            (good + "." + raw(b"\xff\xfe") + ".s", "not valid JSON"),
            (f"{good}.{segment({})}.si+g", "signature segment is not base64url"),
            ("", "3 dot-separated segments"),
        ]
        for value, message in cases:
            with self.subTest(value=value):
                result = run("jwt", value)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        nested_ok = '{"a":' + "[" * 63 + "]" * 63 + "}"  # exactly 64 levels
        code, report = run_json("jwt", "--now", str(NOW), f"{good}.{raw(nested_ok.encode())}.s")
        self.assertEqual((code, flag_ids(report)), (1, ["missing_exp"]))
        self.assertEqual(enc.json_depth(report["claims"]), enc.MAX_JSON_DEPTH)
        too_deep = '{"a":' + "[" * 64 + "]" * 64 + "}"
        result = run("jwt", f"{good}.{raw(too_deep.encode())}.s")
        self.assertEqual(result.returncode, 2)
        self.assertIn("nested deeper than 64 levels", result.stderr)
        deep = "[" * 100_000 + "]" * 100_000
        nested = base64.urlsafe_b64encode(deep.encode()).rstrip(b"=").decode()
        result = run("jwt", "--file", str(self._write(f"{good}.{nested}.s")))
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def _write(self, text: str) -> Path:
        path = self.dir / "t"
        path.write_text(text)
        return path

    def test_now_option_validation(self):
        value = token({"alg": "HS256"}, {"exp": NOW + 60})
        for bad in ("-1", "abc", "1.5"):
            with self.subTest(now=bad):
                self.assertEqual(run("jwt", "--now", bad, value).returncode, 2)

    def test_control_characters_in_claims_are_sanitized_in_text(self):
        value = token({"alg": "HS256"}, {"exp": NOW + 60, "name": "\x1b[31mred"})
        result = run("jwt", "--now", str(NOW), value)
        self.assertNotIn("\x1b", result.stdout)


class HelpTests(unittest.TestCase):
    def test_python_help_for_every_command(self):
        self.assertEqual(run("--help").returncode, 0)
        for command, options in (("encode", ("--codec", "--file", "--no-padding", "--output",
                                             "--force", "--json")),
                                 ("decode", ("--codec", "--output", "--force")),
                                 ("identify", ("--file", "--json")),
                                 ("jwt", ("--now", "--file", "--json"))):
            with self.subTest(command=command):
                result = run(command, "--help")
                self.assertEqual(result.returncode, 0)
                for option in options:
                    self.assertIn(option, result.stdout)

    def test_module_help_documents_every_option(self):
        text = (ROOT / "src/lib/enc702/enc702.help").read_text(encoding="utf-8")
        self.assertTrue(text.splitlines()[0].startswith("Encoding Workbench"))
        for word in ("encode", "decode", "identify", "jwt", "--codec", "--file",
                     "--no-padding", "--output", "--force", "--now", "--json",
                     "Exit codes:", *enc.CODECS):
            self.assertIn(word, text)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperTests(unittest.TestCase):
    def wrapper(self, *args: str, input_text: str | None = None):
        return subprocess.run(["bash", str(WRAPPER), *args], cwd=ROOT, capture_output=True,
                              text=True, timeout=60, env=OFFLINE_ENV, input=input_text,
                              stdin=subprocess.DEVNULL if input_text is None else None,
                              check=False)

    def test_help_exits_zero(self):
        help_text = (ROOT / "src/lib/enc702/enc702.help").read_text(encoding="utf-8")
        for flag in ("--help", "-h"):
            result = self.wrapper(flag)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(help_text.strip(), result.stdout)

    def test_non_interactive_run(self):
        result = self.wrapper("encode", "--codec", "base64", "hello world")
        self.assertEqual((result.returncode, result.stdout), (0, "aGVsbG8gd29ybGQ=\n"))
        result = self.wrapper("decode", "--codec", "hex", "zz")
        self.assertEqual(result.returncode, 2)

    def test_interactive_menu_without_terminal(self):
        result = self.wrapper(input_text="1\nhex\nhi\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("6869", result.stdout)
        self.assertNotIn("Press Enter", result.stdout + result.stderr)
        result = self.wrapper(input_text="2\n\naGk=\n")
        self.assertIn("hi", result.stdout)
        result = self.wrapper(input_text="3\ndeadbeef\n")
        self.assertIn("- hex", result.stdout)
        value = token({"alg": "none"}, {"sub": "x"}, signature="")
        result = self.wrapper(input_text=f"4\n{value}\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("alg_none", result.stdout)
        self.assertNotIn(value, result.stdout)
        result = self.wrapper(input_text="9\n")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.wrapper().returncode, 2)

    def test_scripts_are_executable(self):
        for path in (WRAPPER, ROOT / "src/lib/enc702/enc702.sh"):
            self.assertTrue(os.access(path, os.X_OK), path)


if __name__ == "__main__":
    unittest.main()
