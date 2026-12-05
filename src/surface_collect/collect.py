"""
Road-surface run logger for collect.ino (CSE 157, Murphy's Law).

Setup:   pip install pyserial
Run:     python collect.py            (auto-finds the board)
         python collect.py --port COM8

For each run it asks for car, surface, speed and run number, records the
samples to data/<car>_<surface>_<speed>mph_r<run>.csv, and adds a row to
data/trial_log.csv. Raw files are never overwritten.
"""
import argparse, csv, os, sys, time
from datetime import datetime
import serial
from serial.tools import list_ports

def find_port():
    ports = list(list_ports.comports())
    for p in ports:
        d = f"{p.description} {p.manufacturer or ''}".lower()
        if any(k in d for k in ("xiao", "seeed", "silicon labs", "jlink", "usb serial", "usbmodem")):
            return p.device
    if len(ports) == 1:
        return ports[0].device
    print("Available ports:", [p.device for p in ports])
    sys.exit("Could not pick a port. Rerun with --port COMx (or /dev/tty...).")

def open_port(port, baud):
    while True:
        try:
            if not os.path.exists(port) and not port.upper().startswith("COM"):
                port = find_port()
            ser = serial.Serial(port, baud, timeout=2)
            time.sleep(2)
            print(f"Connected to {port}")
            return ser, port
        except Exception as e:
            print(f"Can't open {port} ({e}).")
            input("Replug the board's USB cable, then press Enter to retry...")

def ask(prompt, default=""):
    v = input(f"{prompt}" + (f" [{default}]" if default else "") + ": ").strip()
    return v or default

def parse(line):
    try:
        p = [float(x) for x in line.split(",")]
    except ValueError:
        return None
    if len(p) != 4 or any(abs(a) > 8 for a in p[1:]):
        return None
    return p

def record(ser, n, skip=10):
    ser.reset_input_buffer()
    rows, bad, got = [], 0, 0
    while len(rows) < n:
        raw = ser.readline().decode("ascii", "ignore").strip()
        if not raw:
            continue
        if raw.startswith("#"):
            continue
        p = parse(raw)
        if p is None:
            bad += 1
            continue
        got += 1
        if got <= skip:
            continue
        rows.append(p)
        if len(rows) % 500 == 0:
            print(f"  {len(rows)}/{n}")
    return rows, bad

def unique_path(path):
    base, ext = os.path.splitext(path)
    i = 2
    while os.path.exists(path):
        path = f"{base}_{i}{ext}"
        i += 1
    return path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--out", default="data/logger_runs")
    args = ap.parse_args()

    port = args.port or find_port()
    os.makedirs(args.out, exist_ok=True)
    log_path = os.path.join(args.out, "trial_log.csv")
    new_log = not os.path.exists(log_path)

    ser, port = open_port(port, args.baud)

    car, surface, speed, run, samples = "fit", "asphalt", "10", "1", "1500"
    while True:
        print("\n--- New run (Ctrl+C to quit) ---")
        car = ask("Car (accord/fit/f150/...)", car)
        surface = ask("Surface (asphalt/gravel/transition/rumble/idle_on/idle_off)", surface)
        speed = ask("Target mph (0 if parked)", speed)
        run = ask("Run number", run)
        samples = ask("Samples (1500 = 15 s at 100 Hz)", samples)
        notes = ask("Notes (optional)")

        name = f"{car}_{surface}_{speed}mph_r{run}.csv"
        path = unique_path(os.path.join(args.out, name))
        input("Get to speed, then press Enter to START. Tap the board 3x right after.")
        start = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        while True:
            try:
                rows, bad = record(ser, int(samples))
                break
            except (KeyboardInterrupt, EOFError):
                raise
            except Exception as e:
                print(f"\n  Board disconnected ({e}). Nothing was saved for this run.")
                try:
                    ser.close()
                except Exception:
                    pass
                input("  Replug the USB cable and press Enter to reconnect...")
                ser, port = open_port(port, args.baud)
                input("  Get back to speed, then press Enter to REDO this run. Tap the board 3x.")
                start = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["time_ms", "ax", "ay", "az"])
            w.writerows([[int(r[0])] + r[1:] for r in rows])

        dt = [b[0] - a[0] for a, b in zip(rows, rows[1:])]
        rate = 1000 * (len(dt)) / (rows[-1][0] - rows[0][0]) if len(rows) > 1 else 0
        gaps = sum(1 for d in dt if d > 2.5 * (1000 / max(rate, 1)))
        gps = ask("GPS speed reached (mph)")
        video = ask("Video recorded? (y/n)", "y")

        with open(log_path, "a", newline="") as f:
            w = csv.writer(f)
            if new_log:
                w.writerow(["file", "car", "surface", "target_mph", "gps_mph", "run",
                            "start_time", "samples", "measured_hz", "bad_lines", "gaps", "video", "notes"])
                new_log = False
            w.writerow([os.path.basename(path), car, surface, speed, gps, run, start,
                        len(rows), f"{rate:.1f}", bad, gaps, video, notes])

        print(f"Saved {path}: {len(rows)} samples, {rate:.1f} Hz, {bad} bad lines, {gaps} gaps")
        if gaps or abs(rate - 100) > 5 and abs(rate - 200) > 10:
            print("  WARNING: check this run (rate off or samples dropped). Consider redoing it.")
        run = str(int(run) + 1) if run.isdigit() else run

if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nDone.")
