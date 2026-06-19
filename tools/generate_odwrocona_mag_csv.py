import argparse
import csv
import math
import statistics


def load_windows(path, delimiter):
    windows = []
    with open(path, newline="", encoding="utf-8") as csvfile:
        reader = csv.reader(csvfile, delimiter=delimiter)
        for line_no, row in enumerate(reader, start=1):
            values = [float(value.strip()) for value in row if value.strip()]
            if len(values) % 3 != 0:
                raise ValueError(f"Line {line_no} has {len(values)} values, not a multiple of 3")
            windows.append(values)
    return windows


def transform_sample(x, y, z, mode):
    if mode == "flip-x":
        return x, -y, -z
    if mode == "flip-y":
        return -x, y, -z
    if mode == "flip-xy":
        return -x, -y, z
    raise ValueError(f"Unsupported mode: {mode}")


def transform_window(window, mode):
    out = []
    for index in range(0, len(window), 3):
        x, y, z = window[index], window[index + 1], window[index + 2]
        tx, ty, tz = transform_sample(x, y, z, mode)
        out.extend([tx, ty, tz])
    return out


def write_windows(path, windows, delimiter, precision):
    fmt = f"{{:.{precision}f}}"
    with open(path, "w", newline="", encoding="utf-8") as csvfile:
        writer = csv.writer(csvfile, delimiter=delimiter, lineterminator="\n")
        for window in windows:
            writer.writerow([fmt.format(value) for value in window])


def summarize(windows):
    triples = []
    for window in windows:
        triples.extend(
            (window[index], window[index + 1], window[index + 2])
            for index in range(0, len(window), 3)
        )

    xs = [item[0] for item in triples]
    ys = [item[1] for item in triples]
    zs = [item[2] for item in triples]
    norms = [math.sqrt(x * x + y * y + z * z) for x, y, z in triples]

    return {
        "rows": len(windows),
        "values_per_row": sorted({len(window) for window in windows}),
        "samples": len(triples),
        "mean": (statistics.mean(xs), statistics.mean(ys), statistics.mean(zs)),
        "stdev": (
            statistics.pstdev(xs),
            statistics.pstdev(ys),
            statistics.pstdev(zs),
        ),
        "norm_mean": statistics.mean(norms),
    }


def print_summary(label, summary):
    mean = ", ".join(f"{value:.4f}" for value in summary["mean"])
    stdev = ", ".join(f"{value:.4f}" for value in summary["stdev"])
    print(label)
    print(f"  rows: {summary['rows']}")
    print(f"  values_per_row: {summary['values_per_row']}")
    print(f"  samples: {summary['samples']}")
    print(f"  mean XYZ: {mean}")
    print(f"  stdev XYZ: {stdev}")
    print(f"  mean norm: {summary['norm_mean']:.4f}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate synthetic upside-down LIS2MDL windows from normal lying windows."
    )
    parser.add_argument("--input", required=True, help="Input CSV with normal lying windows")
    parser.add_argument("--output", required=True, help="Output CSV for synthetic upside-down windows")
    parser.add_argument("--delimiter", default=";", help="CSV delimiter")
    parser.add_argument(
        "--mode",
        default="flip-x",
        choices=["flip-x", "flip-y", "flip-xy"],
        help="180-degree rotation model; default flip-x keeps X and inverts Y/Z",
    )
    parser.add_argument("--precision", type=int, default=2)
    args = parser.parse_args()

    source = load_windows(args.input, args.delimiter)
    generated = [transform_window(window, args.mode) for window in source]
    write_windows(args.output, generated, args.delimiter, args.precision)

    print_summary("source", summarize(source))
    print_summary("generated", summarize(generated))
    print(f"saved: {args.output}")


if __name__ == "__main__":
    main()
