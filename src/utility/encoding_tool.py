#!/usr/bin/env python3
"""Encoding Workbench (enc702): offline encode, decode, identify and JWT inspection.

Codecs: base64, base64url, base32, hex, url (percent-encoding) and html
(entities). Input comes from a TEXT argument, --file PATH or stdin ("-"),
at most 1 MiB. 'jwt' decodes a JSON Web Token WITHOUT verifying its
signature and never prints the signature. No network access is used.
"""
from __future__ import annotations

import argparse
import base64
import binascii
from collections.abc import Mapping
import contextlib
from datetime import datetime, timezone
import html
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time
from typing import Any
import urllib.parse

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.mforce.toolkit import (EXIT_ISSUES, EXIT_OK, FORMATS,  # noqa: E402
                                bounded_int, build_parser, emit, error, open_regular_file,
                                sanitize, to_json,
                                run_main)

TOOL_ID = "enc702"
SCHEMA_VERSION = 1
CODECS = ("base64", "base64url", "base32", "hex", "url", "html")
MAX_INPUT_BYTES = 1024 * 1024
PREVIEW_CHARS = 60
FUTURE_LEEWAY_SECONDS = 60
MAX_LIFETIME_SECONDS = 30 * 24 * 3600
MAX_EPOCH = 253402300799  # 9999-12-31T23:59:59Z
MAX_JSON_DEPTH = 64
ASYMMETRIC_PREFIXES = ("RS", "PS", "ES")
SEVERITIES = ("high", "medium", "low", "info")
JWT_WARNING = ("This token is sensitive (treat it like a password) and was NOT verified: "
               "the signature was not checked, so the claims may be forged.")
DIGEST_LENGTHS = {32: "MD5", 40: "SHA-1", 56: "SHA-224", 64: "SHA-256", 96: "SHA-384",
                  128: "SHA-512"}

B64_RE = re.compile(r"[A-Za-z0-9+/]*={0,2}")
B64URL_RE = re.compile(r"[A-Za-z0-9_-]*={0,2}")
B32_RE = re.compile(r"[A-Za-z2-7]*={0,6}")
HEX_RE = re.compile(r"[0-9A-Fa-f]*")
PERCENT_RE = re.compile(r"%[0-9A-Fa-f]{2}")
BAD_PERCENT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")
ENTITY_RE = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
WHITESPACE_RE = re.compile(r"\s+")

EPILOG = """examples:
  encoding_tool.py encode --codec base64 'hello world'
  encoding_tool.py decode --codec hex 68656c6c6f
  printf '%s' 'a%20b' | encoding_tool.py decode --codec url -
  encoding_tool.py decode --codec base64 --file blob.b64 --output blob.bin
  encoding_tool.py identify 'aGVsbG8gd29ybGQ='
  encoding_tool.py jwt --file token.txt

Exit codes per command: encode/decode/identify 0 on success; jwt 0 when no
high or medium flag was raised, 1 otherwise; 2 for invalid input or usage."""


class InputError(ValueError):
    """Invalid input; reported as ``Error: ...`` with exit code 2."""


# ------------------------------------------------------------------------------ input
def read_limited_stream(stream) -> bytes:
    data = stream.read(MAX_INPUT_BYTES + 1)
    if len(data) > MAX_INPUT_BYTES:
        raise InputError("input is larger than the 1 MiB limit")
    return data


def read_input(text: str | None, file: str | None) -> tuple[bytes, str]:
    """Return ``(data, source)`` from exactly one of TEXT, ``-`` (stdin) or --file."""
    if file is not None and text is not None:
        raise InputError("give either TEXT (or - for stdin) or --file, not both")
    if file is not None:
        try:
            with open_regular_file(file) as handle:
                return read_limited_stream(handle), "file"
        except FileNotFoundError:
            raise InputError(f"input file does not exist: {file}") from None
        except ValueError as exc:
            raise InputError(str(exc)) from None
        except OSError as exc:
            raise InputError(f"input file cannot be read: {exc.strerror}") from None
    if text is None:
        raise InputError("no input; give TEXT, --file PATH or - to read stdin")
    if text == "-":
        return read_limited_stream(sys.stdin.buffer), "stdin"
    data = text.encode("utf-8", "surrogateescape")
    if len(data) > MAX_INPUT_BYTES:
        raise InputError("input is larger than the 1 MiB limit")
    return data, "argument"


def as_text(data: bytes, what: str = "input") -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError(f"{what} is not valid UTF-8 text") from None


def strip_whitespace(text: str) -> str:
    return WHITESPACE_RE.sub("", text)


def pad(text: str, block: int) -> str:
    return text + "=" * (-len(text) % block)


# ----------------------------------------------------------------------------- codecs
def encode_bytes(data: bytes, codec: str, padding: bool = True) -> str:
    if codec == "base64":
        out = base64.b64encode(data).decode("ascii")
    elif codec == "base64url":
        out = base64.urlsafe_b64encode(data).decode("ascii")
    elif codec == "base32":
        out = base64.b32encode(data).decode("ascii")
    elif codec == "hex":
        return data.hex()
    elif codec == "url":
        return urllib.parse.quote_from_bytes(data, safe="")
    elif codec == "html":
        return html.escape(as_text(data), quote=True)
    else:
        raise InputError(f"unknown codec: {codec}")
    return out if padding else out.rstrip("=")


def decode_base64_family(text: str, codec: str) -> bytes:
    cleaned = strip_whitespace(text)
    pattern = B64_RE if codec == "base64" else B64URL_RE
    if not pattern.fullmatch(cleaned):
        raise InputError(f"invalid {codec} input: unexpected character")
    stripped = cleaned.rstrip("=")
    if len(stripped) % 4 == 1:
        raise InputError(f"invalid {codec} input: wrong length")
    if "=" in cleaned and len(cleaned) % 4:
        raise InputError(f"invalid {codec} input: incorrect padding")
    altchars = b"-_" if codec == "base64url" else None
    try:
        return base64.b64decode(pad(stripped, 4), altchars=altchars, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InputError(f"invalid {codec} input: {exc}") from None


def decode_text(text: str, codec: str) -> bytes:
    if codec in ("base64", "base64url"):
        return decode_base64_family(text, codec)
    if codec == "base32":
        cleaned = strip_whitespace(text)
        if not B32_RE.fullmatch(cleaned):
            raise InputError("invalid base32 input: unexpected character")
        stripped = cleaned.rstrip("=")
        if "=" in cleaned and len(cleaned) % 8:
            raise InputError("invalid base32 input: incorrect padding")
        try:
            return base64.b32decode(pad(stripped, 8), casefold=True)
        except (binascii.Error, ValueError) as exc:
            raise InputError(f"invalid base32 input: {exc}") from None
    if codec == "hex":
        cleaned = strip_whitespace(text)
        if cleaned[:2] in ("0x", "0X"):
            cleaned = cleaned[2:]
        if not HEX_RE.fullmatch(cleaned):
            raise InputError("invalid hex input: only 0-9 and a-f are allowed")
        if len(cleaned) % 2:
            raise InputError("invalid hex input: odd number of digits")
        return bytes.fromhex(cleaned)
    if codec == "url":
        if BAD_PERCENT_RE.search(text):
            raise InputError("invalid url input: '%' must be followed by two hex digits")
        return urllib.parse.unquote_to_bytes(text)
    if codec == "html":
        return html.unescape(text).encode("utf-8", "surrogatepass")
    raise InputError(f"unknown codec: {codec}")


def describe_result(data: bytes) -> tuple[str, str, list[str]]:
    """Return ``(result, encoding, notes)``; non-UTF-8 bytes are shown as hex."""
    notes: list[str] = []
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        notes.append("result is not valid UTF-8; shown as hex")
        return data.hex(), "hex", notes
    if sanitize(text, allow_newlines=True) != text:
        notes.append("result contains control characters or terminal escape sequences; "
                     "text output escapes or removes them, use --json or --output for "
                     "the exact result")
    return text, "utf-8", notes


def write_output(path: str, data: bytes, force: bool) -> None:
    """Write ``data`` with mode 0600; refuse to overwrite unless ``force``.

    An existing file is never written in place (that would keep its old,
    possibly world-readable mode): the data goes to a new 0600 temporary file
    in the same folder, which then replaces the old file.
    """
    flags = os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        info = None
    except OSError as exc:
        raise InputError(f"output path cannot be inspected: {exc.strerror}") from None
    if info is not None:
        if not force:
            raise InputError(f"output file exists: {path} (use --force to overwrite)")
        if stat.S_ISLNK(info.st_mode):
            raise InputError("output path is a symlink; refusing to write through it")
        if not stat.S_ISREG(info.st_mode):
            raise InputError("output path exists and is not a regular file")
        parent, name = os.path.split(path)
        try:
            descriptor, temp_name = tempfile.mkstemp(dir=parent or ".", prefix=f".{name}.",
                                                     suffix=".tmp")
        except OSError as exc:
            raise InputError(f"output file cannot be written: {exc.strerror}") from None
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except OSError as exc:
            with contextlib.suppress(OSError):
                os.unlink(temp_name)
            raise InputError(f"output file cannot be written: {exc.strerror}") from None
        return
    flags |= os.O_CREAT | os.O_EXCL
    try:
        descriptor = os.open(path, flags, 0o600)
    except OSError as exc:
        raise InputError(f"output file cannot be written: {exc.strerror}") from None
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)


def run_codec(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    data, source = read_input(args.text, args.file)
    if args.command == "encode":
        result_bytes = encode_bytes(data, args.codec, padding=not args.no_padding).encode("ascii")
    else:
        if args.no_padding:
            raise InputError("--no-padding applies to encode only")
        result_bytes = decode_text(as_text(data), args.codec)
    report: dict[str, Any] = {
        "tool": TOOL_ID, "schema_version": SCHEMA_VERSION, "command": args.command,
        "codec": args.codec, "source": source, "input_bytes": len(data),
        "output_bytes": len(result_bytes), "result": None, "result_encoding": None,
        "written_to": None, "notes": [], "limits": {"max_input_bytes": MAX_INPUT_BYTES},
    }
    if args.output is not None:
        write_output(args.output, result_bytes, args.force)
        report["written_to"] = args.output
        report["notes"].append("output file written with mode 0600")
    else:
        if args.force:
            raise InputError("--force applies only together with --output")
        result, encoding, notes = describe_result(result_bytes)
        report.update(result=result, result_encoding=encoding)
        report["notes"].extend(notes)
    return report, EXIT_OK


def render_codec(report: Mapping[str, Any]) -> list[str]:
    if report["written_to"] is not None:
        return [f"Wrote {report['output_bytes']} byte(s) to {report['written_to']} (mode 0600)."]
    return [report["result"]]


# --------------------------------------------------------------------------- identify
def text_preview(data: bytes) -> tuple[bool, str | None]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False, None
    printable = sanitize(text, allow_newlines=True) == text and "\x00" not in text
    if not printable:
        return False, None
    return True, sanitize(text, max_length=PREVIEW_CHARS)


def b64url_json(segment: str, duplicates: list[dict[str, Any]] | None = None) -> Any:
    """Decode one JWT segment as strict JSON.

    Duplicate object keys keep the last value (as most JSON parsers do); when
    ``duplicates`` is given, every repeated key is appended to it with all of
    its values in order, so the caller can flag the parser-differential risk.
    """
    if not B64URL_RE.fullmatch(segment) or "=" in segment or len(segment) % 4 == 1:
        raise InputError("segment is not unpadded base64url")
    raw = base64.urlsafe_b64decode(pad(segment, 4))

    def pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        seen: dict[str, list[Any]] = {}
        for key, item in pairs:
            seen.setdefault(key, []).append(item)
            result[key] = item
        if duplicates is not None:
            duplicates.extend({"key": key, "values": values}
                              for key, values in seen.items() if len(values) > 1)
        return result

    try:
        value = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant,
                           parse_float=_finite_float, object_pairs_hook=pairs_hook)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise InputError("segment is not valid JSON") from None
    if json_depth(value) > MAX_JSON_DEPTH:
        raise InputError(f"segment JSON is nested deeper than {MAX_JSON_DEPTH} levels")
    return value


def json_depth(value: Any) -> int:
    """Return the container nesting depth of a parsed JSON value (iteratively)."""
    deepest = 0
    pending = [(value, 1)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, dict):
            children = list(item.values())
        elif isinstance(item, list):
            children = item
        else:
            continue
        deepest = max(deepest, depth)
        if depth > MAX_JSON_DEPTH:
            return depth
        pending.extend((child, depth + 1) for child in children)
    return deepest


def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-standard JSON constant {name}")


def _finite_float(text: str) -> float:
    value = float(text)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError("number out of range")
    return value


def candidate(encoding: str, confidence: str, reasons: list[str], decoded: bytes | None):
    is_text, preview = (False, None) if decoded is None else text_preview(decoded)
    return {"encoding": encoding, "confidence": confidence, "reasons": reasons,
            "decoded_bytes": None if decoded is None else len(decoded),
            "decoded_is_text": is_text, "preview": preview}


def identify(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    value = text.strip()
    if not value:
        return found
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    compact = strip_whitespace(value)
    parts = value.split(".")
    if len(parts) == 3 and all(parts[:2]):
        try:
            header = b64url_json(parts[0])
            claims = b64url_json(parts[1])
        except (InputError, binascii.Error):
            header = claims = None
        if isinstance(header, dict) and isinstance(claims, dict) and "alg" in header:
            found.append(candidate("jwt", "high", [
                "three dot-separated base64url segments",
                f"header is a JSON object with alg={sanitize(header['alg'], 20)}",
                "use the jwt command to inspect it (signature is never shown)"], None))
            return found
    if compact and HEX_RE.fullmatch(compact) and len(compact) % 2 == 0:
        decoded = bytes.fromhex(compact)
        reasons = [f"only hex digits, even length ({len(decoded)} bytes)"]
        confidence = "medium"
        if len(compact) in DIGEST_LENGTHS:
            reasons.append(f"length matches a {DIGEST_LENGTHS[len(compact)]} digest")
            confidence = "high"
        elif text_preview(decoded)[0]:
            reasons.append("decodes to printable UTF-8 text")
            confidence = "high"
        found.append(candidate("hex", confidence, reasons, decoded))
    for codec, pattern in (("base64", B64_RE), ("base64url", B64URL_RE)):
        if not compact or not pattern.fullmatch(compact):
            continue
        if codec == "base64url" and not re.search(r"[-_]", compact) and "=" in compact:
            continue  # padded and without - or _: plain base64 covers it
        try:
            decoded = decode_base64_family(compact, codec)
        except InputError:
            continue
        reasons = [f"only {codec} alphabet characters"]
        padded = len(compact) % 4 == 0
        reasons.append("length is a multiple of 4" if padded
                       else "unpadded (length is not a multiple of 4)")
        if codec == "base64" and re.search(r"[+/]", compact):
            reasons.append("contains + or /")
        if codec == "base64url" and re.search(r"[-_]", compact):
            reasons.append("contains - or _")
        is_text = text_preview(decoded)[0]
        if is_text:
            reasons.append("decodes to printable UTF-8 text")
        if is_text and (padded or codec == "base64url"):
            confidence = "high"
        elif is_text or (padded and len(compact) >= 8):
            confidence = "medium"
        else:
            confidence = "low"
        found.append(candidate(codec, confidence, reasons, decoded))
    if compact and B32_RE.fullmatch(compact) and compact.upper() == compact:
        try:
            decoded = decode_text(compact, "base32")
        except InputError:
            decoded = None
        if decoded is not None:
            reasons = ["only base32 alphabet characters (A-Z, 2-7)"]
            if len(compact) % 8 == 0:
                reasons.append("length is a multiple of 8")
            is_text = text_preview(decoded)[0]
            if is_text:
                reasons.append("decodes to printable UTF-8 text")
            confidence = "high" if is_text and "=" in compact else (
                "medium" if is_text or "=" in compact else "low")
            found.append(candidate("base32", confidence, reasons, decoded))
    escapes = PERCENT_RE.findall(value)
    if escapes and not BAD_PERCENT_RE.search(value):
        decoded = urllib.parse.unquote_to_bytes(value)
        reasons = [f"{len(escapes)} valid percent-escape(s)"]
        is_text = text_preview(decoded)[0]
        if is_text:
            reasons.append("decodes to printable UTF-8 text")
        found.append(candidate("url", "high" if is_text else "medium", reasons, decoded))
    entities = ENTITY_RE.findall(value)
    if entities and html.unescape(value) != value:
        decoded = html.unescape(value).encode("utf-8", "surrogatepass")
        found.append(candidate("html", "high" if len(entities) > 1 else "medium",
                               [f"{len(entities)} HTML entity reference(s)"], decoded))
    order = {name: index for index, name in enumerate(("high", "medium", "low"))}
    found.sort(key=lambda item: (order[item["confidence"]], item["encoding"]))
    return found


def run_identify(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    data, source = read_input(args.text, args.file)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    candidates = identify(text) if text is not None else []
    notes = []
    if text is None:
        notes.append("input is not valid UTF-8 text, so it is not an encoded text form")
    elif not candidates:
        notes.append("no plausible encoding found")
    report = {"tool": TOOL_ID, "schema_version": SCHEMA_VERSION, "command": "identify",
              "source": source, "input_bytes": len(data), "candidates": candidates,
              "notes": notes, "limits": {"max_input_bytes": MAX_INPUT_BYTES}}
    return report, EXIT_OK


def render_identify(report: Mapping[str, Any]) -> list[str]:
    lines = ["MFORCE / ENCODING WORKBENCH — IDENTIFY (OFFLINE)",
             f"Input: {report['input_bytes']} byte(s) from {report['source']}"]
    for item in report["candidates"]:
        lines.append(f"- {item['encoding']} ({item['confidence']} confidence)")
        for reason in item["reasons"]:
            lines.append(f"    {reason}")
        if item["preview"] is not None:
            lines.append(f"    preview: {item['preview']}")
        elif item["decoded_bytes"] is not None:
            lines.append(f"    decodes to {item['decoded_bytes']} byte(s) of binary data")
    lines.extend(f"Note: {note}" for note in report["notes"])
    lines.append("These are guesses from the character set and structure; verify them.")
    return lines


# -------------------------------------------------------------------------------- jwt
def iso_time(value: Any) -> str | None:
    if not is_number(value):
        return None
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, OSError, ValueError):
        return None


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def duplicate_message(kind: str, item: Mapping[str, Any]) -> str:
    values = ", ".join(sanitize(to_json(value, indent=None), max_length=60)
                       for value in item["values"])
    return (f"{kind} '{sanitize(item['key'], max_length=40)}' appears "
            f"{len(item['values'])} times ({values}); verifiers may use different values "
            "(shown above: the last one)")


def jwt_flags(header: dict[str, Any], claims: dict[str, Any], signature: str,
              now: float, duplicates: Mapping[str, list[dict[str, Any]]] | None = None
              ) -> list[dict[str, str]]:
    flags: list[dict[str, str]] = []

    def add(flag_id: str, severity: str, message: str) -> None:
        flags.append({"id": flag_id, "severity": severity, "message": message})

    duplicates = duplicates or {}
    for item in duplicates.get("header", []):
        add("duplicate_header_key", "medium", duplicate_message("header key", item))
    for item in duplicates.get("claims", []):
        add("duplicate_claim", "medium", duplicate_message("claim", item))

    alg = header.get("alg")
    alg_text = alg if isinstance(alg, str) else ""
    if alg_text.lower() == "none":
        add("alg_none", "high", "alg is 'none': the token is unsigned and must never be "
                                "accepted")
    elif not alg_text:
        add("missing_alg", "medium", "header has no string 'alg'")
    if not signature and alg_text.lower() != "none":
        add("empty_signature", "medium", "signature segment is empty although alg is not "
                                         "'none'")
    exp = claims.get("exp")
    iat = claims.get("iat")
    nbf = claims.get("nbf")
    if "exp" not in claims:
        add("missing_exp", "medium", "no 'exp' claim: the token never expires")
    elif not is_number(exp):
        add("invalid_exp", "medium", "'exp' is not a numeric date")
    elif exp <= now:
        add("expired", "medium", f"token expired at {iso_time(exp)}")
    for name, value in (("iat", iat), ("nbf", nbf)):
        if name in claims and not is_number(value):
            add(f"invalid_{name}", "low", f"'{name}' is not a numeric date")
    if is_number(nbf) and nbf > now + FUTURE_LEEWAY_SECONDS:
        add("nbf_in_future", "low", f"token is not valid before {iso_time(nbf)}")
    if is_number(iat) and iat > now + FUTURE_LEEWAY_SECONDS:
        add("iat_in_future", "medium", f"issued-at {iso_time(iat)} lies in the future "
                                       "(clock skew or forged token)")
    if is_number(exp):
        start = iat if is_number(iat) else now
        if exp - start > MAX_LIFETIME_SECONDS:
            basis = "exp - iat" if is_number(iat) else "remaining validity"
            add("long_lifetime", "medium", f"lifetime longer than 30 days ({basis}: "
                                           f"{int((exp - start) // 86400)} days)")
    if (alg_text.startswith(ASYMMETRIC_PREFIXES) or alg_text == "EdDSA") and "kid" not in header:
        add("missing_kid", "info", f"asymmetric alg {alg_text} without 'kid': the verifier "
                                   "must know which key to use")
    order = {name: index for index, name in enumerate(SEVERITIES)}
    flags.sort(key=lambda item: (order[item["severity"]], item["id"], item["message"]))
    return flags


def parse_jwt(token: str, duplicates: dict[str, list[dict[str, Any]]] | None = None
              ) -> tuple[dict[str, Any], dict[str, Any], str]:
    value = token.strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    parts = value.split(".")
    if len(parts) == 5:
        raise InputError("this looks like an encrypted JWE (5 segments); only signed JWS "
                         "tokens (3 segments) can be inspected")
    if len(parts) != 3:
        raise InputError(f"a JWT has 3 dot-separated segments, found {len(parts)}")
    if duplicates is not None:
        duplicates.update(header=[], claims=[])
    try:
        header = b64url_json(parts[0], None if duplicates is None else duplicates["header"])
        claims = b64url_json(parts[1], None if duplicates is None else duplicates["claims"])
    except (InputError, binascii.Error) as exc:
        raise InputError(f"invalid JWT: {exc}") from None
    if not isinstance(header, dict):
        raise InputError("invalid JWT: header is not a JSON object")
    if not isinstance(claims, dict):
        raise InputError("invalid JWT: claims are not a JSON object")
    if parts[2] and not B64URL_RE.fullmatch(parts[2]):
        raise InputError("invalid JWT: signature segment is not base64url")
    return header, claims, parts[2]


def run_jwt(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    data, source = read_input(args.text, args.file)
    duplicates: dict[str, list[dict[str, Any]]] = {}
    header, claims, signature = parse_jwt(as_text(data, "token"), duplicates)
    now = float(args.now) if args.now is not None else time.time()
    flags = jwt_flags(header, claims, signature, now, duplicates)
    times = {name: iso_time(claims[name]) for name in ("exp", "iat", "nbf") if name in claims}
    report = {"tool": TOOL_ID, "schema_version": SCHEMA_VERSION, "command": "jwt",
              "source": source, "verified": False, "warning": JWT_WARNING,
              "header": header, "claims": claims, "duplicate_keys": duplicates,
              "times_utc": times,
              "signature_present": bool(signature), "flags": flags,
              "evaluated_at": iso_time(now),
              "limits": {"max_input_bytes": MAX_INPUT_BYTES,
                         "future_leeway_seconds": FUTURE_LEEWAY_SECONDS,
                         "max_lifetime_seconds": MAX_LIFETIME_SECONDS}}
    issues = any(flag["severity"] in ("high", "medium") for flag in flags)
    return report, EXIT_ISSUES if issues else EXIT_OK


def render_jwt(report: Mapping[str, Any]) -> list[str]:
    lines = ["MFORCE / ENCODING WORKBENCH — JWT INSPECTION (OFFLINE, UNVERIFIED)",
             f"WARNING: {report['warning']}",
             "Header:"]
    lines.extend("  " + line for line in to_json(report["header"]).split("\n"))
    lines.append("Claims:")
    lines.extend("  " + line for line in to_json(report["claims"]).split("\n"))
    for name, value in sorted(report["times_utc"].items()):
        lines.append(f"{name}: {value if value is not None else 'not a valid numeric date'}")
    lines.append("Signature: " + ("present (not shown, not verified)"
                                  if report["signature_present"] else "empty"))
    lines.append(f"Evaluated at: {report['evaluated_at']}")
    if report["flags"]:
        lines.append("Flags:")
        for flag in report["flags"]:
            lines.append(f"  [{flag['severity'].upper()}] {flag['id']}: {flag['message']}")
    else:
        lines.append("Flags: none")
    return lines


# ------------------------------------------------------------------------------ CLI
def add_common(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("text", nargs="?", metavar="TEXT",
                     help="input text, or - to read stdin (at most 1 MiB)")
    sub.add_argument("--file", metavar="PATH",
                     help="read input from a regular file (at most 1 MiB; symlinks refused)")
    group = sub.add_mutually_exclusive_group()
    group.add_argument("--format", choices=FORMATS, default=None, dest="sub_format",
                       help="output format (default: text)")
    group.add_argument("--json", action="store_const", const="json", dest="sub_format",
                       help="alias for --format json")


def build_cli() -> argparse.ArgumentParser:
    parser = build_parser(
        "Encode, decode and identify text encodings and inspect JSON Web Tokens "
        "without verifying them. Offline; input at most 1 MiB.", epilog=EPILOG,
        prog="encoding_tool.py")
    # Plain ArgumentParser for subcommands: the toolkit parser class would reset
    # a top-level --json to "text" when the subcommand namespace is merged.
    commands = parser.add_subparsers(dest="command", metavar="COMMAND",
                                     parser_class=argparse.ArgumentParser)
    for name, summary in (("encode", "encode input with a codec"),
                          ("decode", "decode input with a codec")):
        sub = commands.add_parser(name, help=summary, description=summary)
        sub.add_argument("--codec", "-c", choices=CODECS, required=True,
                         help="codec to use")
        add_common(sub)
        sub.add_argument("--no-padding", action="store_true",
                         help="encode: omit trailing '=' (base64, base64url, base32)")
        sub.add_argument("--output", metavar="PATH",
                         help="write the raw result to a new file (mode 0600) instead of "
                              "printing it")
        sub.add_argument("--force", action="store_true",
                         help="with --output: overwrite an existing regular file")
    sub = commands.add_parser("identify", help="guess plausible encodings of the input",
                              description="guess plausible encodings of the input")
    add_common(sub)
    sub = commands.add_parser("jwt", help="inspect a JWT without verifying it",
                              description="decode a JWT header and claims WITHOUT verifying "
                                          "the signature; the signature is never printed")
    add_common(sub)
    sub.add_argument("--now", type=bounded_int(0, MAX_EPOCH), metavar="EPOCH",
                     help="evaluate time claims at this Unix time instead of the clock")
    return parser


RUNNERS = {"encode": (run_codec, render_codec), "decode": (run_codec, render_codec),
           "identify": (run_identify, render_identify), "jwt": (run_jwt, render_jwt)}


def main(argv: list[str] | None = None) -> int:
    parser = build_cli()
    args = parser.parse_args(argv)
    if args.command is None:
        return error("choose a command: encode, decode, identify or jwt (see --help)")
    sub_format = getattr(args, "sub_format", None)
    if sub_format and args.format != "text" and sub_format != args.format:
        return error("conflicting output formats")
    fmt = sub_format or args.format
    runner, renderer = RUNNERS[args.command]
    try:
        report, status = runner(args)
    except InputError as exc:
        return error(exc)
    emit(report, fmt, renderer)
    if fmt == "text":
        for note in report.get("notes", []):
            if args.command in ("encode", "decode"):
                sys.stderr.write(f"Note: {sanitize(note)}\n")
    return status


if __name__ == "__main__":
    run_main(main)
