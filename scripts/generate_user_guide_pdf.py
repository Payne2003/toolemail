"""Generate USER_GUIDE.pdf from docs/USER_GUIDE.md for GitHub Release attachment."""

from __future__ import annotations

import sys
from pathlib import Path

from fpdf import FPDF, XPos, YPos

ROOT = Path(__file__).resolve().parent.parent


def _ascii_safe(text: str) -> str:
    replacements = {
        "—": "-",
        "–": "-",
        "•": "*",
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "→": "->",
        "←": "<-",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")


def main() -> int:
    src = ROOT / "docs" / "USER_GUIDE.md"
    dst = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "release" / "USER_GUIDE.pdf"
    if not src.is_file():
        print(f"Missing {src}", file=sys.stderr)
        return 1

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(
        pdf.epw,
        10,
        "HanaMedia Email Finder Pro v1.1.0 - User Guide",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.ln(4)

    for raw_line in src.read_text(encoding="utf-8").splitlines():
        line = _ascii_safe(raw_line)
        pdf.set_x(pdf.l_margin)
        if line.startswith("# "):
            pdf.set_font("Helvetica", "B", 14)
            pdf.multi_cell(pdf.epw, 8, line[2:], new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(2)
        elif line.startswith("## "):
            pdf.set_font("Helvetica", "B", 12)
            pdf.multi_cell(pdf.epw, 7, line[3:], new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(1)
        elif line.startswith("### "):
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.multi_cell(pdf.epw, 6.5, line[4:], new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        elif not line.strip():
            pdf.ln(2)
        else:
            pdf.set_font("Helvetica", "", 10)
            pdf.multi_cell(pdf.epw, 5.5, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    dst.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(dst))
    print(f"Generated PDF guide: {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
