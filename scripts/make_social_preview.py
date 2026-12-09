"""Generate docs/assets/social-preview.png (1280x640) for the repository."""

from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

NAME = "maintenance-db"
DESCRIPTION = (
    "ER model and PostgreSQL schema for a factory of self-healing machines, with a "
    "synthetic data generator and analytical queries."
)
BG = "#0d1117"
FG = "#e6edf3"
MUTED = "#8b949e"
PANEL = "#161b22"
LINE = "#30363d"
BLUE = "#58a6ff"
GREEN = "#3fb950"
ORANGE = "#d29922"
PURPLE = "#bc8cff"
RED = "#f85149"

OUT = Path(__file__).resolve().parent.parent / "docs" / "assets" / "social-preview.png"

BOX_W, BOX_H = 2.5, 1.55
# table -> (column, row, accent colour, field lines); row 0 is the top row.
TABLES = {
    "plants": (0, 0, BLUE, ["plant_id  PK", "name", "country"]),
    "machines": (1, 0, BLUE, ["machine_id  PK", "plant_id  FK", "model"]),
    "components": (2, 0, ORANGE, ["component_id  PK", "machine_id  FK", "part_id  FK"]),
    "work_orders": (0, 1, GREEN, ["work_order_id  PK", "machine_id  FK", "fault_id  FK"]),
    "faults": (1, 1, RED, ["fault_id  PK", "machine_id  FK", "root_cause_id  FK"]),
    "sensors": (2, 1, ORANGE, ["sensor_id  PK", "machine_id  FK", "component_id  FK"]),
    "measurements": (2, 2, PURPLE, ["sensor_id  PK, FK", "measured_at  PK", "value"]),
}
# (parent, child): one-to-many relationships drawn as 1 ---- N.
RELATIONS = [
    ("plants", "machines"),
    ("machines", "components"),
    ("machines", "faults"),
    ("faults", "work_orders"),
    ("components", "sensors"),
    ("sensors", "measurements"),
]


def box_origin(col: int, row: int) -> tuple[float, float]:
    return col * 3.5, (2 - row) * 2.3


def draw_er(ax: plt.Axes) -> None:
    """ER sketch of the core tables with one-to-many relationships."""
    ax.set_xlim(-0.1, 9.6)
    ax.set_ylim(-0.1, 6.2)
    ax.set_aspect("equal")
    ax.axis("off")
    for parent, child in RELATIONS:
        (pc, pr, *_), (cc, cr, *_) = TABLES[parent], TABLES[child]
        px, py = box_origin(pc, pr)
        cx, cy = box_origin(cc, cr)
        if pr == cr:  # horizontal link, parent on the left or right
            left, right = (px, cx) if px < cx else (cx, px)
            y = py + BOX_H / 2
            ax.plot([left + BOX_W, right], [y, y], color=MUTED, lw=1.8, zorder=1)
            ax.text(
                left + BOX_W + 0.12,
                y + 0.18,
                "1" if left == px else "N",
                color=FG,
                fontsize=10,
                family="monospace",
                ha="left",
            )
            ax.text(
                right - 0.12,
                y + 0.18,
                "N" if left == px else "1",
                color=FG,
                fontsize=10,
                family="monospace",
                ha="right",
            )
        else:  # vertical link, parent above the child
            x = px + BOX_W / 2
            ax.plot([x, x], [cy + BOX_H, py], color=MUTED, lw=1.8, zorder=1)
            ax.text(x + 0.12, py - 0.2, "1", color=FG, fontsize=10, family="monospace")
            ax.text(x + 0.12, cy + BOX_H + 0.1, "N", color=FG, fontsize=10, family="monospace")
    for name, (col, row, color, fields) in TABLES.items():
        x, y = box_origin(col, row)
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                BOX_W,
                BOX_H,
                boxstyle="round,pad=0,rounding_size=0.08",
                facecolor=PANEL,
                edgecolor=LINE,
                lw=1.5,
                zorder=2,
            )
        )
        ax.add_patch(
            Rectangle(
                (x, y + BOX_H - 0.45),
                BOX_W,
                0.45,
                facecolor=color,
                alpha=0.9,
                edgecolor="none",
                zorder=3,
            )
        )
        ax.text(
            x + 0.15,
            y + BOX_H - 0.225,
            name,
            color=BG,
            fontsize=11,
            fontweight="bold",
            family="monospace",
            va="center",
            zorder=4,
        )
        for i, field in enumerate(fields):
            ax.text(
                x + 0.15,
                y + BOX_H - 0.72 - i * 0.33,
                field,
                color=FG if "K" in field else MUTED,
                fontsize=9,
                family="monospace",
                va="center",
                zorder=4,
            )


def main() -> None:
    fig = plt.figure(figsize=(12.8, 6.4), dpi=100, facecolor=BG)
    fig.text(0.06, 0.80, NAME, color=FG, fontsize=50, fontweight="bold", va="center")
    fig.add_artist(
        FancyBboxPatch(
            (0.062, 0.675),
            0.07,
            0.008,
            boxstyle="square,pad=0",
            transform=fig.transFigure,
            facecolor=BLUE,
            edgecolor="none",
        )
    )
    fig.text(
        0.06,
        0.58,
        "\n".join(textwrap.wrap(DESCRIPTION, 34)),
        color=MUTED,
        fontsize=19,
        va="top",
        linespacing=1.45,
    )
    ax = fig.add_axes([0.47, 0.03, 0.51, 0.62])
    draw_er(ax)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=100, facecolor=BG)
    plt.close(fig)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
