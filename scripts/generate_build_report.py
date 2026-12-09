"""Generate BUILD_REPORT.md with actual binary sizes, SHA-256 checksums, and platform metadata."""

from __future__ import annotations

import hashlib
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    out_file = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "BUILD_REPORT.md"
    artifacts = [Path(p) for p in sys.argv[2:] if Path(p).is_file()]

    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# BUILD REPORT — HanaMedia Email Finder Pro v1.2.0",
        "",
        f"- **Generated At:** {now}",
        f"- **Build Host:** {platform.system()} {platform.release()} ({platform.machine()})",
        f"- **Python Version:** {platform.python_version()}",
        "- **Packaging Tooling:** PyInstaller 6.12.0 + Inno Setup 6",
        "",
        "## Build Artifacts",
        "",
    ]
    if artifacts:
        lines.append("| File | Size (MB) | SHA-256 |")
        lines.append("|---|---:|---|")
        for p in artifacts:
            size_mb = p.stat().st_size / (1024 * 1024)
            lines.append(f"| `{p.name}` | {size_mb:.2f} MB | `{_sha256(p)}` |")
    else:
        lines.append("No compiled Windows binaries attached to this local report run.")

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote build report to {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
