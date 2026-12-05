"""
Quick check of recorded runs (CSE 157, Murphy's Law). No installs needed.

    python3 check.py                 -> table of every run in data/logger_runs/ (newest last)
    python3 check.py data/logger_runs/FILE.csv   -> detailed report for one run

Vertical vibration is measured along the board's own gravity direction, so a
tilted board still gives the true up/down shaking.
"""
import csv, glob, math, os, sys

FS = 100
SKIP = 200          # skip first 2 s (tap marks)
SEG = 200           # 2 s windows for frequency bands
BANDS = [("slow 2-10Hz", 2, 10), ("mid 10-25Hz", 10, 25), ("fast 25-50Hz", 25, 50)]

def load(path):
    with open(path) as f:
        r = list(csv.DictReader(f))
    t = [float(x["time_ms"]) for x in r]
    a = [(float(x["ax"]), float(x["ay"]), float(x["az"])) for x in r]
    return t, a

def mean3(a):
    n = len(a)
    return tuple(sum(v[i] for v in a) / n for i in range(3))

def angle(u, v):
    nu = math.sqrt(sum(x * x for x in u)); nv = math.sqrt(sum(x * x for x in v))
    c = max(-1, min(1, sum(x * y for x, y in zip(u, v)) / (nu * nv)))
    return math.degrees(math.acos(c))

def vertical(a):
    g = mean3(a); gn = math.sqrt(sum(x * x for x in g)); u = tuple(x / gn for x in g)
    v = [sum(p * q for p, q in zip(s, u)) for s in a]
    w = 50                                   # remove slow drift (< ~2 Hz)
    out = []
    for i in range(len(v)):
        lo, hi = max(0, i - w // 2), min(len(v), i + w // 2)
        out.append(v[i] - sum(v[lo:hi]) / (hi - lo))
    return out, g, gn

HANN = [0.5 - 0.5 * math.cos(2 * math.pi * n / (SEG - 1)) for n in range(SEG)]
COS = [[math.cos(2 * math.pi * k * n / SEG) for n in range(SEG)] for k in range(SEG // 2 + 1)]
SIN = [[math.sin(2 * math.pi * k * n / SEG) for n in range(SEG)] for k in range(SEG // 2 + 1)]

def bands(x):
    tot = {b[0]: 0.0 for b in BANDS}; nseg = 0
    for s in range(0, len(x) - SEG + 1, SEG // 2):
        seg = [x[s + n] * HANN[n] for n in range(SEG)]
        for k in range(1, SEG // 2 + 1):
            f = k * FS / SEG
            re = sum(a * c for a, c in zip(seg, COS[k]))
            im = sum(a * c for a, c in zip(seg, SIN[k]))
            p = (re * re + im * im) / SEG
            for name, lo, hi in BANDS:
                if lo <= f < hi or (hi == 50 and f == 50):
                    tot[name] += p
        nseg += 1
    return {k: v / max(nseg, 1) for k, v in tot.items()}

def analyze(path):
    t, a = load(path)
    n = len(a)
    rate = 1000 * (n - 1) / (t[-1] - t[0]) if n > 1 else 0
    gaps = sum(1 for p, q in zip(t, t[1:]) if q - p > 25)
    body = a[SKIP:] if n > SKIP + SEG else a
    secs = [mean3(body[i:i + FS]) for i in range(0, len(body) - FS + 1, FS)]
    drift = max(angle(secs[0], s) for s in secs) if secs else 0
    v, g, gn = vertical(body)
    rms = math.sqrt(sum(x * x for x in v) / len(v))
    peak = max(abs(x) for x in v)
    b = bands(v)
    return dict(file=os.path.basename(path), n=n, rate=rate, gaps=gaps, drift=drift,
                g=g, gn=gn, rms=rms, peak=peak, bands=b)

def verdict(r):
    issues = []
    if r["n"] < 1000: issues.append("short run")
    if abs(r["rate"] - 100) > 3 and abs(r["rate"] - 200) > 6: issues.append(f"rate {r['rate']:.0f} Hz")
    if r["gaps"]: issues.append(f"{r['gaps']} gaps")
    if r["drift"] > 5: issues.append(f"board moved {r['drift']:.0f} deg")
    if abs(r["gn"] - 1) > 0.1: issues.append(f"gravity {r['gn']:.2f} g (turning/braking?)")
    return "OK" if not issues else "CHECK: " + ", ".join(issues)

def table(paths):
    rows = [analyze(p) for p in paths]
    idle = [r for r in rows if "idle" in r["file"]]
    base = min((r["rms"] for r in idle), default=None)
    print(f"{'file':38s} {'Hz':>5s} {'move':>5s} {'shake g':>8s} {'x idle':>6s} {'slow':>8s} {'mid':>8s} {'fast':>8s}  status")
    for r in rows:
        b = r["bands"]; x = f"{r['rms']/base:6.1f}" if base else "   -  "
        print(f"{r['file'][:38]:38s} {r['rate']:5.1f} {r['drift']:4.1f}d {r['rms']:8.4f} {x} "
              f"{b['slow 2-10Hz']:8.2e} {b['mid 10-25Hz']:8.2e} {b['fast 25-50Hz']:8.2e}  {verdict(r)}")
    print("\nshake = up/down vibration (RMS).  x idle = how many times stronger than parked.")
    print("slow/mid/fast = vibration power in 2-10 / 10-25 / 25-50 Hz. Gravel should be higher in 'slow'.")

def detail(path):
    r = analyze(path); b = r["bands"]; tot = sum(b.values()) or 1
    print(f"File:      {r['file']}")
    print(f"Samples:   {r['n']}  at {r['rate']:.1f} Hz, {r['gaps']} gaps")
    print(f"Board:     gravity ({r['g'][0]:+.2f}, {r['g'][1]:+.2f}, {r['g'][2]:+.2f}) g, moved {r['drift']:.1f} deg during run")
    print(f"Shake:     {r['rms']:.4f} g RMS up/down, biggest bump {r['peak']:.3f} g")
    for k, v in b.items():
        print(f"  {k:13s} {v:9.2e}  ({100*v/tot:4.1f}% of vibration)")
    dom = max(b, key=b.get)
    print(f"Most vibration is {dom.split()[0]}.  Status: {verdict(r)}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        detail(sys.argv[1])
    else:
        files = sorted(glob.glob("data/logger_runs/*.csv"), key=os.path.getmtime)
        files = [f for f in files if not f.endswith("trial_log.csv")]
        if not files: sys.exit("No runs in data/logger_runs/ yet.")
        table(files)
