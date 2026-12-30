# Performance audit

Measured 2026-12-31 on the owner's PC (Ryzen 7 5700U, 16 GB) while one other test job ran, so quiet numbers are better. A throwaway copy of the real database was used (2 projects, 97 tasks, 70 results), on another port, with a stand-in keychain. No model was asked.

## Start and memory

| What | Measured |
|---|---|
| First start, with the update of an old database and its safety copy | 8.4 s |
| Later start until `/api/health` answers | 7.9 s. Loading the Python libraries takes 6.7 s of it |
| Memory after the start | 146 MB |
| Memory after about 450 requests | 170 MB |

## Answers

Twelve requests one after another. Milliseconds.

| Address | First | Median | Worst of the rest | Size |
|---|---|---|---|---|
| `/api/work` (asked every 3 s while busy, 20 s when idle) | 51 | 31 | 48 | 22 kB |
| `/api/overview` | 34 | 15 | 34 | under 1 kB |
| `/api/projects` | 26 | 22 | 37 | 3 kB |
| `/api/components` | 82 | 51 | 74 | 83 kB |
| `/api/capabilities` | 1,999 | 12 | 35 | 5 kB |
| `/api/electronics/tools` | 951 | 940 | 1,023 | 36 kB |
| Results of a small project | 38 | 25 | 48 | 250 kB |
| Results of the Microfactory project | 61 | 61 | 78 | 806 kB |
| New project, with its folder and first Git commit | 1,196 | | | |

200 requests to `/api/work`, ten at once: 29 per second, median 341 ms, 95 % under 459 ms. One browser tab asks once every 3 s at most, so this leaves much room.

## Page

| File | Size | Packed |
|---|---|---|
| Main program | 556 kB | 164 kB |
| 3D part, loaded only when a 3D view opens | 616 kB | 154 kB |
| Electronics page, loaded when opened | 72 kB | 24 kB |
| Styles | 101 kB | 31 kB |

It comes from the same computer, so size hardly matters. The build takes 1.3 s.

## Findings

| ID | Level | Finding | Decision |
|---|---|---|---|
| PERF-01 | P4 | `/api/electronics/tools` takes about 1 s each time, because it asks each installed program for its version again | Left. It is one page, and a kept answer could show a program that is gone |
| PERF-02 | P4 | The results list sends every version of every result in full: 806 kB for one project | Left. It becomes worth a change when a project has some hundred results |
| PERF-03 | P4 | The start takes about 8 s, nearly all of it loading libraries | Left |
| PERF-04 | P3 | The backend tests take 14 to 25 minutes in three parallel parts, and more in one part on CI | Split in CI, see the remediation results |

## Not measured

A quiet PC, a database with thousands of tasks, long use over days, frame rate of the 3D views, model answer times, and GPU use (Dagsmith itself uses none).

Script: `perf.py` in the audit's temporary folder. It starts its own copy and stops it again.
