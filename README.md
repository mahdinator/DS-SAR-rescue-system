# Distributed multi-UAV search and rescue

A distributed system in Python that coordinates a fleet of search-and-rescue drones,
with a human confirming every victim sighting. Every drone, ground station and service
is a separate process; only the environment (terrain, victims, camera, radio) is simulated.

Documents:

- [docs/RESULTS.md](docs/RESULTS.md): every experiment, its numbers and what they mean
- [docs/SETTINGS.md](docs/SETTINGS.md): every component, its settings and the scenarios that exercise it
- [docs/IMPLEMENTED.md](docs/IMPLEMENTED.md): short feature list
- [docs/STATUS.md](docs/STATUS.md): build notes and decisions made while building

## Setup

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Run a scenario

```powershell
.venv\Scripts\python -m sar.launcher.run scenarios/step1.yaml
```

Each run writes to `runs/<timestamp>_<name>/`:

- `events.jsonl`: every event from every node (the logging service's output)
- `logs/<node>.log`: each process's console output
- `summary.json`: the metrics printed at the end, measured against ground truth

Re-print a summary: `.venv\Scripts\python -m sar.tools.report runs/<run directory>`

Override any scenario value for an experiment, and run several at once on different ports:

```powershell
.venv\Scripts\python -m sar.launcher.run scenarios/step3.yaml --name dedup_none --set dedup.kind=none --set base_port=5650
```

## Control center (faults and the observer view)

Every run serves a control center at http://127.0.0.1:8090/ (the launcher prints the address;
parallel runs on other `base_port`s get 8091, 8092, ...). It shows the whole run as only an outside
observer can see it: true drone positions, every radio link's delivery rate, real victims and decoys
next to what the station believes, an event feed and live metrics. From it you can:

- black out a node, cut one link, or jam an area of the map (click to place), for a set number of mission minutes
- change the radio loss everywhere
- kill and restart any drone, station or operator process

Live faults reach the nodes over a control channel and go into the same rulebook as scripted faults.
Child processes never outlive the launcher, even if it is killed. Use `--no-control` to skip the dashboard.

## Station outages and radio jamming

```powershell
.venv\Scripts\python -m sar.launcher.run scenarios/stations_down.yaml   # every station down 15-30 min
.venv\Scripts\python -m sar.launcher.run scenarios/jam_full.yaml        # whole map jammed from 15 min, for good
.venv\Scripts\python -m sar.launcher.run scenarios/jam_temp.yaml        # whole map jammed 15-30 min
```

Drones detect a jam (noise on their channel, no station heard), fly home and, landed at
base, are plugged in (dock link) to upload and get their next job, so the mission goes on
without any radio. Stations raise one radio-jammed alert. Switch the contingency off to
compare: `--set jam.detect=false --set jam.dock_link=false`.

## Review sightings in the browser

```powershell
.venv\Scripts\python -m sar.launcher.run scenarios/step3_demo.yaml
```

Open http://127.0.0.1:8080/ , type your name, then **Claim next (N)**, look at the evidence images,
and **Confirm (C)** or **Reject (R)**. A bot analyst works the same queue; nobody is offered a
cluster someone else holds.

## Experiments

Each design decision is tested as an A/B comparison over several maps (seeds): 12
experiments, 290 missions. Results: [results/experiments/README.md](results/experiments/README.md)
(tables and charts) and [docs/RESULTS.md](docs/RESULTS.md) (what they mean).

```powershell
.venv\Scripts\python -m sar.tools.experiments messaging radio_loss dedup replication prevote tasking tasking_large launch lease_cap --seeds 10 --parallel 8
.venv\Scripts\python -m sar.tools.experiments jam jam_report fleet --seeds 5 --parallel 2
.venv\Scripts\python -m sar.tools.experiments --report-only
```

The raw runs (event logs, ~300 MB) are not committed; finished runs are reused, so a
second call only runs what is missing. Each mission is seeded (map, victims and every
random roll), but it runs as separate processes in real time, so a rerun gives slightly
different numbers: compare means and ranges over the seeds, not single values. Some
older results (messaging, radio_loss, dedup, tasking, launch) were measured before the
jam contingency and Raft pre-vote existed; see [docs/RESULTS.md](docs/RESULTS.md).

## Tests

```powershell
.venv\Scripts\python -m pytest
```

99 tests, including a simulated-network consensus suite.

## Layout

| Package | Role |
| --- | --- |
| `sar/common` | Messages and envelope, config, clocks, bus, node base class, interfaces |
| `sar/world` | World server: seeded terrain, victims, simulated sensor, ground truth |
| `sar/groundstation` | Sortie planner, leased job pool, tasking (POA x POD), battery swap queue, sightings and verdicts |
| `sar/drone` | Flight, lawnmower search, sensing, battery and bingo, reporting |
| `sar/transport` | Emulated radio: link model (range, loss, latency) and fault script |
| `sar/messaging` | Duplicate suppression, outbox with acks and retries, relay rule |
| `sar/membership` | Failure detector |
| `sar/consensus` | Replicated log: Raft and primary-backup, persistence |
| `sar/operator` | Bot analyst and commander bot (stand in for people) |
| `sar/ui` | Web review UI served by a ground station |
| `sar/control` | Control center: process control, live faults, observer dashboard (served by the launcher) |
| `sar/logger` | Event collector |
| `sar/launcher` | Starts and stops every process of a scenario |
| `sar/tools` | Run report (scored against ground truth) and experiment runner |

## Build status

Detailed status, decisions made while building, and measured results: [docs/STATUS.md](docs/STATUS.md). Short feature list: [docs/IMPLEMENTED.md](docs/IMPLEMENTED.md). Each component and its settings: [docs/SETTINGS.md](docs/SETTINGS.md). Experiment findings: [docs/RESULTS.md](docs/RESULTS.md).

1. Minimum loop: world, drones, one ground station, bot operator, static sectors, logging. **Done.**
2. Radio emulator, relay, failure detector, outbox. **Done.**
3. Deduplication and the web review queue. **Done.**
   Control center for faults and observation. **Done.**
4. Ground-station replication (primary-backup and Raft). **Done.**
5. Sortie planner, leases with fencing tokens, POA x POD tasking with re-search. **Done.**
6. Battery, bingo, swap queue at base, staggered launch. **Done.**
7. Chain of command: roles, handover with acceptance, succession, priority zones, alerts, audit. **Done.**
   Operator UI redesign (per-station ops screen). **Done.**
8. Experiment runner, tables and charts (`python -m sar.tools.experiments`; findings in [docs/RESULTS.md](docs/RESULTS.md)). **Done.**
9. Recovery after every station crashes (no searched work lost) and the radio-jamming contingency (detection, dock link, upload trips, alert). **Done.**
10. Raft pre-vote and leader stickiness (on by default), optional lease cap by job length, per-process load measurements (messages, CPU, event-loop lag) and the prevote, lease_cap and fleet experiments. **Done.**
