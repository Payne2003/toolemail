"""Generate SHA256SUMS.txt for release artifacts."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: generate_checksums.py <output_file> <artifact1> [artifact2 ...]")
        return 1
    out = Path(sys.argv[1])
    lines: list[str] = []
    for raw in sys.argv[2:]:
        p = Path(raw)
        if p.is_file():
            digest = sha256_file(p)
            lines.append(f"{digest}  {p.name}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    print(f"Wrote {len(lines)} checksum(s) to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
