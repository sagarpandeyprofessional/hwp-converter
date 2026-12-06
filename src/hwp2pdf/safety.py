"""Guards for untrusted documents: value whitelists, a content policy, bounded unzip."""
import re
import zipfile
from pathlib import Path

# The generated page may use only its own inline styles: no scripts, frames, fonts or URLs.
CSP_META = ('<meta http-equiv="Content-Security-Policy" '
            "content=\"default-src 'none'; style-src 'unsafe-inline'\"/>")
COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
LENGTH_MM = re.compile(r"\d{1,3}(\.\d{1,3})?\s?mm")
HWPX_NEEDED = re.compile(r"Contents/(header|section\d+)\.xml")
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_ENTRIES = 512


def safe_color(value, default="#000000"):
    return value if value and COLOR.fullmatch(value) else default


def safe_length(value, default="0.1mm"):
    return value.replace(" ", "") if value and LENGTH_MM.fullmatch(value) else default


def unpack_hwpx(src, dest):
    """Extract only header.xml and section*.xml, refusing archives that inflate past the limit."""
    with zipfile.ZipFile(src) as package:
        entries = package.infolist()
        if len(entries) > MAX_ENTRIES:
            raise ValueError(f"HWPX has {len(entries)} entries, limit {MAX_ENTRIES}")
        needed = [e for e in entries if HWPX_NEEDED.fullmatch(e.filename)]
        total = sum(e.file_size for e in needed)
        if total > MAX_UNPACKED_BYTES:
            raise ValueError(f"HWPX content inflates to {total // 2**20} MB, limit {MAX_UNPACKED_BYTES // 2**20} MB")
        for entry in needed:
            package.extract(entry, dest)
    return Path(dest) / "Contents"
