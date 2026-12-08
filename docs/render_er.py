"""Render docs/er-diagram.mmd (Mermaid erDiagram subset) to docs/assets/er-diagram.svg.

Dependency-free: parses entities and relationships from the .mmd file and lays them out on a fixed grid.
Usage: python docs/render_er.py
"""

import re
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).parent
GRID = {
    "PLANTS": (0, 0), "TECHNICIANS": (1, 0), "INVENTORY": (2, 0), "PARTS": (3, 0),
    "MACHINES": (0, 1), "WORK_ORDERS": (1, 1), "WORK_ORDER_PARTS": (2, 1), "COMPONENTS": (3, 1),
    "FAULTS": (0, 2), "DIAGNOSES": (1, 2), "FAULT_CAUSES": (2, 2), "SENSORS": (3, 2),
    "SENSOR_TYPES": (2, 3), "MEASUREMENTS": (3, 3),
}  # fmt: skip
W, ROW_H, HEAD, PAD_X, PAD_Y, GAP_X, GAP_Y = 200, 17, 26, 20, 20, 90, 50


def parse(text):
    ents, rels = {}, []
    for m in re.finditer(r"^\s+(\w+) \{\n(.*?)\n\s+\}", text, re.S | re.M):
        ents[m.group(1)] = [ln.split() for ln in m.group(2).strip().splitlines()]
    for m in re.finditer(r'^\s+(\w+) ([|o}{.-]+) (\w+) : "?([^"\n]+)"?$', text, re.M):
        rels.append((m.group(1), m.group(3), m.group(4)))
    return ents, rels


def main():
    ents, rels = parse((HERE / "er-diagram.mmd").read_text(encoding="utf-8"))
    heights = {n: HEAD + ROW_H * len(a) + 6 for n, a in ents.items()}
    row_h = [max(heights[n] for n, (_, r) in GRID.items() if r == i) for i in range(4)]
    ys = [PAD_Y]
    for h in row_h[:-1]:
        ys.append(ys[-1] + h + GAP_Y)
    pos = {n: (PAD_X + c * (W + GAP_X), ys[r]) for n, (c, r) in GRID.items()}
    total_w = PAD_X * 2 + 4 * W + 3 * GAP_X
    total_h = ys[-1] + row_h[-1] + PAD_Y
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {total_h}" '
        f'width="{total_w}" height="{total_h}" font-family="Helvetica, Arial, sans-serif">',
        f'<rect width="{total_w}" height="{total_h}" fill="white"/>',
    ]

    def center(n):
        x, y = pos[n]
        return x + W / 2, y + heights[n] / 2

    def edge(n, tx, ty):
        cx, cy = center(n)
        dx, dy = tx - cx, ty - cy
        hw, hh = W / 2, heights[n] / 2
        s = min(hw / abs(dx) if dx else 1e9, hh / abs(dy) if dy else 1e9)
        return cx + dx * s, cy + dy * s

    for a, b, label in rels:
        ca, cb = center(a), center(b)
        x1, y1 = edge(a, *cb)
        x2, y2 = edge(b, *ca)
        out.append(
            f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="#7a8699"/>'
        )
        out.append(f'<circle cx="{x2:.0f}" cy="{y2:.0f}" r="3.5" fill="#7a8699"/>')
        out.append(
            f'<text x="{(x1 + x2) / 2:.0f}" y="{(y1 + y2) / 2 - 3:.0f}" font-size="9" fill="#556" '
            f'text-anchor="middle" paint-order="stroke" stroke="white" stroke-width="3">{escape(label)}</text>'
        )
    for n, attrs in ents.items():
        x, y = pos[n]
        h = heights[n]
        out.append(
            f'<rect x="{x}" y="{y}" width="{W}" height="{h}" rx="5" fill="#f7f9fc" stroke="#33445c"/>'
        )
        out.append(f'<rect x="{x}" y="{y}" width="{W}" height="{HEAD}" rx="5" fill="#33445c"/>')
        out.append(
            f'<text x="{x + W / 2}" y="{y + 17}" font-size="12" font-weight="bold" fill="white" '
            f'text-anchor="middle">{n.lower()}</text>'
        )
        for i, parts in enumerate(attrs):
            typ, name, *keys = parts
            ty = y + HEAD + 14 + i * ROW_H
            out.append(f'<text x="{x + 10}" y="{ty}" font-size="11" fill="#223">{name}</text>')
            out.append(f'<text x="{x + 120}" y="{ty}" font-size="10" fill="#789">{typ}</text>')
            if keys:
                out.append(
                    f'<text x="{x + W - 8}" y="{ty}" font-size="9" font-weight="bold" fill="#b45309" '
                    f'text-anchor="end">{" ".join(keys)}</text>'
                )
    out.append("</svg>")
    target = HERE / "assets" / "er-diagram.svg"
    target.write_text("\n".join(out), encoding="utf-8")
    print("wrote", target)


if __name__ == "__main__":
    main()
