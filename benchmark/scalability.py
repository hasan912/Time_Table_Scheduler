"""Scalability benchmark: run the full pipeline on fake data of growing size."""

import csv
import os

from benchmark.fake_data import generate
from scheduler.pipeline import run_pipeline

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = [50, 100, 200, 400, 800]
FIELDS = ["classes", "sessions", "edges", "build_time", "coloring_time", "room_time",
          "total_time", "slots_used", "unplaced", "clashes"]


def run_benchmark(sizes=None, seed: int = 42) -> list[dict]:
    """Run the pipeline once per size and return one row (dict) of numbers per size."""
    rows = []
    for size in (sizes or SIZES):
        data = generate(size, seed)
        result = run_pipeline(data)
        rows.append({"classes": size, "sessions": len(data.sessions), "edges": result.edges,
                     "build_time": round(result.build_time, 4),
                     "coloring_time": round(result.coloring_time, 4),
                     "room_time": round(result.room_time, 4),
                     "total_time": round(result.total_time, 4),
                     "slots_used": result.slots_used, "unplaced": len(result.unplaced),
                     "clashes": len(result.check.violations)})
    return rows


def save_results(rows: list[dict], folder: str = HERE) -> tuple[str, str]:
    """Write results.csv and scalability.png (classes vs time). Returns both paths."""
    import matplotlib
    matplotlib.use("Agg")  # draw to a file, no window
    import matplotlib.pyplot as plt

    csv_path = os.path.join(folder, "results.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    png_path = os.path.join(folder, "scalability.png")
    sizes = [r["classes"] for r in rows]
    figure, axis = plt.subplots(figsize=(7, 4))
    axis.plot(sizes, [r["total_time"] for r in rows], marker="o", label="total")
    axis.plot(sizes, [r["build_time"] for r in rows], marker="s", label="conflict graph")
    axis.plot(sizes, [r["coloring_time"] for r in rows], marker="^", label="colouring + repair")
    axis.plot(sizes, [r["room_time"] for r in rows], marker="d", label="rooms")
    axis.set_xlabel("Number of classes")
    axis.set_ylabel("Time (seconds)")
    axis.set_title("Scheduler scalability")
    axis.grid(True, alpha=0.3)
    axis.legend()
    figure.tight_layout()
    figure.savefig(png_path, dpi=120)
    plt.close(figure)
    return csv_path, png_path


if __name__ == "__main__":
    results = run_benchmark()
    print(save_results(results))
    for row in results:
        print(row)
