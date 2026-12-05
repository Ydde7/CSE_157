"""
Convert recordings from the 3-axis logger (collect.ino + collect.py) into the
team dataset format used by src/Classifier.ipynb.

Logger file (input):   time_ms,ax,ay,az        header row, values in g
Dataset file (output): one vertical acceleration value per line, in g, no header

"Vertical" is measured along the board's own gravity direction (the average
acceleration over the run), so a tilted board still gives the true up/down
vibration:   v[n] = a[n] . g_hat,   g_hat = mean(a) / |mean(a)|
Gravity is kept in the signal (values sit near 1.0), the same as the existing
Z-only files; the notebook removes the mean itself. No other filtering is done.

Runs recorded at 200 Hz are low-pass filtered and downsampled to 100 Hz,
because the notebook assumes 100 Hz.

Usage (from the repo root):
    python3 src/surface_collect/convert_logger.py data/logger_runs/accord_*.csv
        -> writes to data/converted/ only (nothing in the team dataset changes)

    python3 src/surface_collect/convert_logger.py FILES... --split test
        -> writes to data/dataset/Test/ and adds "<file>,<label>" rows to
           data/dataset/test_labels.csv  (asphalt/road = 0, gravel = 1)

Options:
    --split train|test   add the runs to the team dataset and its label file
    --skip-s SECONDS     drop the start of each run (e.g. 2 for tap marks)
    --force              overwrite output files that already exist
"""
import argparse
import os
import sys

import numpy as np

TARGET_HZ = 100
MIN_SAMPLES = 1401      # Classifier.ipynb reads rows [0:1400] after a header line
LABELS = {"asphalt": 0, "road": 0, "gravel": 1}
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPLITS = {
    "train": ("data/dataset/Training", "data/dataset/train_labels.csv"),
    "test": ("data/dataset/Test", "data/dataset/test_labels.csv"),
}


def load(path):
    """Read time_ms,ax,ay,az; skip any malformed rows."""
    rows = []
    with open(path) as f:
        header = f.readline().strip().split(",")
        if header[:4] != ["time_ms", "ax", "ay", "az"]:
            raise ValueError(f"not a logger file (header is {header})")
        for line in f:
            parts = line.strip().split(",")
            if len(parts) != 4:
                continue
            try:
                rows.append([float(p) for p in parts])
            except ValueError:
                continue
    if len(rows) < 2:
        raise ValueError("fewer than 2 valid rows")
    d = np.array(rows)
    return d[:, 0], d[:, 1:]


def lowpass_fir(x, cutoff_hz, fs, taps=101):
    """Zero-phase Hamming-windowed-sinc low-pass (numpy only)."""
    n = np.arange(taps) - (taps - 1) / 2
    h = np.sinc(2 * cutoff_hz / fs * n) * np.hamming(taps)
    h /= h.sum()
    pad = taps // 2
    xp = np.pad(x, pad, mode="edge")
    return np.convolve(xp, h, mode="valid")


def tilt_deg(a, fs):
    """Largest angle between the first 1 s mean and any later 1 s mean."""
    step = int(round(fs))
    means = [a[i:i + step].mean(axis=0) for i in range(0, len(a) - step + 1, step)]
    if len(means) < 2:
        return 0.0
    u = means[0] / np.linalg.norm(means[0])
    return max(np.degrees(np.arccos(np.clip(m @ u / np.linalg.norm(m), -1, 1))) for m in means)


def convert(path, skip_s):
    t, a = load(path)
    fs = 1000 * (len(t) - 1) / (t[-1] - t[0])
    gaps = int(np.sum(np.diff(t) > 2.5 * 1000 / fs))
    notes = []

    if abs(fs - 200) < 10:
        a = np.column_stack([lowpass_fir(a[:, i], 40, fs) for i in range(3)])[::2]
        notes.append(f"downsampled {fs:.0f} -> 100 Hz")
        fs = fs / 2
    elif abs(fs - TARGET_HZ) > 5:
        raise ValueError(f"sample rate {fs:.1f} Hz is neither ~100 nor ~200 Hz")

    a = a[int(round(skip_s * fs)):]
    g = a.mean(axis=0)
    gn = np.linalg.norm(g)
    v = (a * (g / gn)).sum(axis=1)   # same as a @ g_hat; avoids spurious numpy/Accelerate matmul warnings

    drift = tilt_deg(a, fs)
    if gaps:
        notes.append(f"WARNING {gaps} timing gaps")
    if drift > 5:
        notes.append(f"WARNING board moved {drift:.0f} deg; vertical axis is unreliable")
    if abs(gn - 1) > 0.1:
        notes.append(f"WARNING gravity measured {gn:.2f} g")
    if len(v) < MIN_SAMPLES:
        notes.append(f"WARNING only {len(v)} samples; the notebook expects {MIN_SAMPLES}+")
    return v, fs, notes


def label_for(name):
    for key, lab in LABELS.items():
        if f"_{key}_" in name or name.startswith(f"{key}_"):
            return lab
    return None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+")
    p.add_argument("--split", choices=SPLITS)
    p.add_argument("--skip-s", type=float, default=0.0)
    p.add_argument("--force", action="store_true")
    args = p.parse_args()

    if args.split:
        out_dir, label_path = (os.path.join(REPO, x) for x in SPLITS[args.split])
    else:
        out_dir, label_path = os.path.join(REPO, "data/converted"), None
    os.makedirs(out_dir, exist_ok=True)

    existing_labels = set()
    if label_path and os.path.exists(label_path):
        with open(label_path) as f:
            existing_labels = {line.split(",")[0].strip() for line in f if line.strip()}

    new_labels, failed = [], 0
    for path in args.files:
        name = os.path.basename(path)
        if name == "trial_log.csv":
            continue
        label = label_for(name)
        if args.split and label is None:
            print(f"SKIP  {name}: not asphalt/road/gravel, so it has no label")
            continue
        out = os.path.join(out_dir, name)
        if os.path.exists(out) and not args.force:
            print(f"SKIP  {name}: {out} exists (use --force to overwrite)")
            continue
        try:
            v, fs, notes = convert(path, args.skip_s)
        except ValueError as e:
            print(f"FAIL  {name}: {e}")
            failed += 1
            continue
        np.savetxt(out, v, fmt="%.5f")
        print(f"OK    {name}: {len(v)} samples at {fs:.0f} Hz"
              + (f", label {label}" if label is not None else "")
              + "".join(f"\n      {n}" for n in notes))
        if label_path and name not in existing_labels:
            new_labels.append(f"{name}, {label}")

    if new_labels:
        with open(label_path, "rb+") as f:
            f.seek(0, os.SEEK_END)
            if f.tell():
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":
                    f.write(b"\n")
            f.write(("\n".join(new_labels) + "\n").encode())
        print(f"Added {len(new_labels)} rows to {os.path.relpath(label_path, REPO)}")
    print(f"Output: {os.path.relpath(out_dir, REPO)}/")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
