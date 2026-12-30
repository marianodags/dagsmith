# Circuit simulation

How Dagsmith reads a SPICE netlist, runs it and measures the result. Code: `spice.py` (reading, running, measuring), `spice_examples.py` (examples), `electronics.py` (API and storage), `ngspice_run.py` (the library in its own process). What was checked is in [ELECTRONICS_VALIDATION.md](ELECTRONICS_VALIDATION.md).

## Simulators

| Simulator | State | How it is started |
|---|---|---|
| ngspice | Verified on this computer: version 47, the library that comes with KiCad | `python -I ngspice_run.py ngspice.dll job.json` |
| ngspice as a program | Never tried with the real program | `ngspice_con -n -b -r 0.raw 0.cir` |
| LTspice | Not verified. Tested only with files made by our own test | `LTspice.exe -b 0.cir`, then its `.raw` and `.log` are read |
| QSPICE | Not verified. Tested only with files made by our own test | `QSPICE64.exe 0.cir`, then its `.qraw` is read |

LTspice and QSPICE are not installed here. Dagsmith looks for them only in their usual folders. A run with one of them carries a warning not to trust it.

Sources for the last two:

- LTspice: [command line and folders](https://analogdevicesinc.github.io/ltspice-reference/ai_ref/LTSPICE-QUICKSTART.html), [the options numdgt and plotwinsize](https://analogdevicesinc.github.io/ltspice-reference/ai_ref/SIMULATION-COMMANDS-REFERENCE.html). Analog Devices describes no layout of the `.raw` file on these pages. The layout comes from [the PyLTSpice notes](https://pyltspice.readthedocs.io/en/latest/varia/raw_file.html). A file whose size does not fit its header is refused.
- QSPICE: [Qorvo's own Python code](https://github.com/Qorvo/PyQSPICE/blob/main/src/PyQSPICE/qspice.py) starts the program with the netlist as its only argument. Its author says that `.qraw` is [very similar to Berkeley SPICE](https://forum.qorvo.com/t/running-qspice-from-command-line/14182). No exact description from the maker was found. Users in the forum name more options. Dagsmith uses none of them.

## What a netlist may have

The first line is the title. Everything that is not in this list is refused with the line number and a reason.

- Parts: R C L K V I E F G H B D Q J M S W T X.
- Models: D, NPN, PNP, NMOS, PMOS, VDMOS, NJF, PJF, SW, CSW, R, C, L.
- Commands: `.model`, `.param`, `.subckt`, `.ends`, `.ic`, `.nodeset`, `.options` (a fixed list of options), `.temp`, `.global`, `.end`.
- Not used, and named in the warnings: `.op .dc .tran .ac .noise .meas .print .plot .save .probe .backanno`. You choose the analysis and the measures outside the netlist.
- Comments are kept in the stored netlist. The simulator does not get them.

Refused, among others: `.include`, `.lib`, `.control`, `.exec`, `.step`, `*ng_script`, `*#`, A parts, quotes, paths, sources from a file, letters outside ASCII, names of nets with `/`, `LAPLACE`, `TABLE` and `POLY` (KiCad's ngspice has no part for them), and a circuit without the net 0. The net `gnd` is the same as `0`.

Limits: 64 kB, 2000 lines, 4000 characters in a joined line, subcircuits 5 deep, 5000 parts, 200 000 points asked for, 1 000 000 points given back.

## Analyses and measures

| Analysis | Settings | Measures |
|---|---|---|
| `op` | none | `at` |
| `dc` | `source`, `start`, `stop`, `step` | `at max min pp avg rms max_at min_at` |
| `tran` | `step`, `stop`, `start`, `max_step`, `uic` | those of `dc`, and `rise_time fall_time` (10% to 90%) |
| `ac` | `sweep` (`dec`, `oct`, `lin`), `points`, `start`, `stop` | `at max min max_at min_at phase freq_3db` |
| `noise` | `output`, `source`, `sweep`, `points`, `start`, `stop` | `at max min total` |

A measure has `kind`, `signal`, `name`, `at`, `from`, `to`, `expected` and `tolerance_percent` (1 when left out). Signals are `v(net)`, `v(net,net)`, `i(part)` for V, L, E and H, and `onoise` or `inoise` for noise. For the current through another part, put a 0 V source in its wire.

- Dagsmith computes every measure itself, in Python, from all points that the simulator stored. The simulator's `.meas` is not used.
- In `ac`, `at`, `max` and `min` are in V or A. The chart shows decibels and degrees.
- `freq_3db` is the first place above the highest point where the size is 1/sqrt(2) of that point. Start low enough, or the highest point is already on the slope.
- `total` adds up the noise with straight lines between the points.
- A measure without a value is `null`. With an expected value it counts as `fail`.

## Variations

- `{"kind": "sweep", "part": "R1", "values": [1000, 2200]}`
- `{"kind": "tolerance", "percents": {"R1": 5, "R2": 5}}`: every corner, for at most 6 parts. A worse case between the corners is possible.
- `{"kind": "monte_carlo", "percents": {"R1": 5}, "count": 100, "seed": 1}`: at most 200 runs, drawn evenly between the limits. It is not a yield forecast.

Only R, C, L, V and I with a plain number can change. The main result is the circuit as drawn. The family has only the changed runs. The chart then shows one signal, for at most 11 of the runs, and says so. All runs together may give about 20 million values and take 120 seconds. When ngspice gives up inside one run, all runs of the job are lost and the job counts as failed.

## What is kept

Table `electronics_runs`, one row for each run, also for a refused, failed or stopped one. Such a run has no curves and no values. The chart keeps about 2000 points: the first, the last, and the lowest and highest of every curve in each slice. `reduced` says when points were left out. The log is shortened, and keys are blacked out. A run can take about 300 kB, and nothing deletes old runs yet. Each run leaves a line in the safety log.

## Differences between simulators

Dagsmith warns about these. It knows no others.

| What | ngspice 47 | LTspice | Known from |
|---|---|---|---|
| `idt()`, `sdt()` | No | Yes | Tried `idt` here; LTspice's list of functions |
| `if(a,b,c)` | No | Yes | Tried here; LTspice's list of functions |
| `a ? b : c` | Yes | Not in its list | Tried here; LTspice's list of operators |
| `Rser=` and similar on a part | No | Yes | Tried `Rser` on a capacitor here; LTspice's list of parts |
| `TRNOISE`, `TRRANDOM` | Yes | Not in its list | ngspice manual, not tried here |
| Option `rshunt` | Yes | It has `gshunt` | ngspice manual, not tried here |
| `1A` | Reads 1 atto, 1e-18 | Not known | Tried here. Dagsmith refuses it: write 1 |
| `4k7` | Reads 4k | Reads 4.7k | Tried here; LTspice's list of numbers. Dagsmith refuses it |

LTspice's lists: [parts and functions](https://analogdevicesinc.github.io/ltspice-reference/ai_ref/CIRCUIT-ELEMENTS-REFERENCE.html), [numbers](https://analogdevicesinc.github.io/ltspice-reference/ai_ref/SPICE-SYNTAX-REFERENCE.html). About QSPICE no page of its maker could be read, so nothing is claimed.

## Safety

- The simulator never gets your text. Dagsmith writes a new netlist from the lines that it understood.
- A simulator starts only through `safety.run_tool`: a temporary folder, no keys in its environment, 120 seconds, 4 GB of memory, and a limit on processes. Everything it started ends with it.
- Only one simulation runs at a time. A second one waits 5 seconds and then gets the answer 409.
- There is no sandbox for files or the network. The simulator runs with your rights. The strict list is what keeps a netlist from reading a file. A bug in the simulator itself is not covered.

## API

All under `/api/electronics`: `GET examples`, `POST parse`, `POST runs`, `GET runs`, `GET runs/{id}`, `POST compare`, `GET projects/{id}/pump-switch`, `POST export` (`spice`, `ltspice`, `bom_csv`). `POST runs` stores a refused run and answers 201 with the status `refused`.
