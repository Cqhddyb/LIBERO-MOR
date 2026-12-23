#!/usr/bin/env python3
"""Render Figure 4 from the committed Table 1 CSV."""
from __future__ import annotations

import argparse
import csv
import html
import re
from pathlib import Path


DIMENSIONS = (
    ("Clean", "Clean"),
    ("C1_Spatial", "C1"),
    ("C2_Language", "C2"),
    ("C3_Recovery", "C3"),
    ("C4_Sensor", "C4"),
    ("C5_Memory", "C5"),
)
PERCENT_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)%")


def parse_percent(value: str) -> float | None:
    if value.strip().upper() == "NC":
        return None
    match = PERCENT_RE.match(value)
    if not match:
        raise ValueError(f"Could not parse percentage from {value!r}")
    return float(match.group(1))


def render(input_csv: Path, output_svg: Path) -> None:
    with input_csv.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError("Table 1 has no rows")

    width = 980
    left = 210
    top = 112
    cell_w = 112
    row_h = 38
    cell_h = 25
    height = top + len(rows) * row_h + 84
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="24" y="30" font-family="sans-serif" font-size="17" font-weight="bold" fill="#111111">Figure 4: Cross-model diagnostic separation</text>',
        '<text x="24" y="55" font-family="sans-serif" font-size="12" fill="#495057">Applicable success rate by capability probe, generated from the committed Table 1 CSV</text>',
        '<text x="24" y="78" font-family="sans-serif" font-size="11" fill="#495057">Darker cells indicate higher applicable SR; NC is not applicable and is excluded from the denominator.</text>',
    ]

    for col_idx, (_, label) in enumerate(DIMENSIONS):
        x = left + col_idx * cell_w + cell_w / 2
        parts.append(
            f'<text x="{x:.1f}" y="{top - 18}" text-anchor="middle" font-family="sans-serif" font-size="12" font-weight="bold" fill="#111111">{html.escape(label)}</text>'
        )

    for row_idx, row in enumerate(rows):
        y = top + row_idx * row_h
        parts.append(
            f'<text x="{left - 12}" y="{y + 18}" text-anchor="end" font-family="sans-serif" font-size="12" fill="#111111">{html.escape(row["display_name"])}</text>'
        )
        for col_idx, (key, _) in enumerate(DIMENSIONS):
            value = parse_percent(row[key])
            x = left + col_idx * cell_w
            if value is None:
                fill = "#e9ecef"
                text_fill = "#495057"
                label = "NC"
            else:
                intensity = int(round(238 - 150 * value / 100.0))
                fill = f"rgb({intensity},{min(220, intensity + 12)},{min(245, intensity + 35)})"
                text_fill = "#111111"
                label = f"{value:.1f}%"
            parts.append(
                f'<rect x="{x + 3}" y="{y}" width="{cell_w - 6}" height="{cell_h}" rx="2" fill="{fill}" stroke="#ffffff"/>'
            )
            parts.append(
                f'<text x="{x + cell_w / 2:.1f}" y="{y + 17}" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="bold" fill="{text_fill}">{label}</text>'
            )

    footer_y = top + len(rows) * row_h + 22
    parts.extend([
        f'<rect x="{left}" y="{footer_y}" width="14" height="14" rx="2" fill="#e9ecef"/>',
        f'<text x="{left + 21}" y="{footer_y + 11}" font-family="sans-serif" font-size="11" fill="#495057">NC: not applicable</text>',
        f'<text x="{left + 180}" y="{footer_y + 11}" font-family="sans-serif" font-size="11" fill="#495057">Source: table1_multidim_capabilities.csv</text>',
        '</svg>',
    ])
    output_svg.parent.mkdir(parents=True, exist_ok=True)
    output_svg.write_text("\n".join(parts) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table1", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    render(args.table1, args.output)
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
