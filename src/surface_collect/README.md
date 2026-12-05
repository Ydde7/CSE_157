# Surface data logger (Chinomso)

Three-axis logger for the XIAO MG24 Sense: timestamp + X, Y, Z at a steady
100 Hz (or 200 Hz), 4 decimals, 115200 baud. Raw files are never overwritten.
Run every command from the repo root.

| File | What it does |
|---|---|
| `collect/collect.ino` | Board firmware. Streams `time_ms,ax,ay,az` on a `micros()` timer, ±4 g range. |
| `collect.py` | Records runs to `data/logger_runs/` and adds a row per run to `data/logger_runs/trial_log.csv`. |
| `check.py` | Quick quality check: sample rate, gaps, board movement, vibration per band. |
| `convert_logger.py` | Converts runs to the team dataset format (one vertical value per line). |

## Upload the sketch
1. Arduino IDE → open `src/surface_collect/collect/collect.ino`
2. Board: XIAO MG24 Sense. Library: Seeed Arduino LSM6DS3 (Library Manager)
3. Tools → Port → your board, then Upload
4. Optional check: Serial Monitor at 115200 should show `time_ms,ax,ay,az` lines. Close it before recording.

## Record
```
pip install pyserial
python3 src/surface_collect/collect.py              # finds the board's port
python3 src/surface_collect/collect.py --port COM8  # Windows
```
Answer the prompts for each run. The first 10 startup samples are dropped.
Files are named `<car>_<surface>_<speed>mph_r<run>.csv`, e.g. `accord_gravel_15mph_r3.csv`.

## Check and convert
```
python3 src/surface_collect/check.py                                   # table of all runs
python3 src/surface_collect/check.py data/logger_runs/FILE.csv         # one run in detail
python3 src/surface_collect/convert_logger.py data/logger_runs/*.csv   # -> data/converted/
```
Add `--split train` or `--split test` to `convert_logger.py` to add asphalt/gravel runs
to `data/dataset/` and its label file.

## 200 Hz runs
Change `#define SAMPLE_HZ 100` to `200` in the sketch, re-upload, and enter 3000 samples for 15 s.
`convert_logger.py` downsamples 200 Hz runs to 100 Hz for the team notebook.

## Data so far
`data/logger_runs/`: Honda Accord Hybrid, 2026-11-13, board on the center console, 5 mph or parked.
Runs r4 and r6 had a loose board (it moved 74–109°); leave them out of training.
See the progress report, Section 7.
