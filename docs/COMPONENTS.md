# Components: what we built, what we used, and the caveats

This document lists every component of the system: what it does, the libraries and
techniques it is built on, and its known caveats (limits, simplifications, and what a
real deployment would need). Measured results are in [RESULTS.md](RESULTS.md); the
build history and decisions are in [STATUS.md](STATUS.md).

## Overview

| # | Component | Code | Main technique | Built with |
|---|---|---|---|---|
| 1 | Launcher and process model | `sar/launcher`, `sar/control/procs.py` | one OS process per node, scripted faults | `asyncio`, `subprocess`, YAML, Windows job objects |
| 2 | Message bus and envelope | `sar/common/bus.py`, `messages.py` | peer-to-peer publish/subscribe, no broker | `pyzmq` (PUB/SUB), `msgpack` |
| 3 | Radio emulator and faults | `sar/transport` | receiver-side deterministic link model | `hashlib` (BLAKE2b) |
| 4 | Reliable messaging | `sar/messaging` | acks, retries with back-off, store-and-forward, relay, dock link | standard library |
| 5 | Failure detection | `sar/membership`, `sar/common/stations.py` | heartbeats + timeouts, jam classification | standard library |
| 6 | Clocks | `sar/common/clock.py` | shared mission timeline, Lamport clocks | standard library |
| 7 | World server and sensor | `sar/world` | seeded terrain, probabilistic detection, synthetic thermal crops | `pyzmq` (DEALER/ROUTER) |
| 8 | Drone node | `sar/drone` | lawnmower search, battery and bingo, link-loss and jam failsafes | `asyncio` |
| 9 | Ground-station replication | `sar/consensus`, `sar/groundstation/station.py` | Raft or primary-backup log (CP) + anti-entropy sets (AP) | JSON Lines files |
| 10 | Deduplication and review | `sar/groundstation/dedup.py`, `review.py` | single-linkage clustering, claim leases, compare-and-set | standard library |
| 11 | Planning and job leases | `sar/groundstation/planner.py`, `pool.py`, `tasking.py` | sortie-sized jobs, fencing tokens, POA x POD search theory | standard library |
| 12 | Battery swap queue | `station.py` (swap loop) | FIFO queue on the leader (soft state) | standard library |
| 13 | Chain of command | `sar/groundstation/command.py` | replicated roles, apply-time permission checks, two-step handover | standard library |
| 14 | Operators (bots) | `sar/operator` | simulated analyst and commander | `asyncio` |
| 15 | Web interfaces | `sar/ui`, `sar/control` | control center + one operator UI per station | `FastAPI`, `uvicorn`, `websockets`, HTML canvas |
| 16 | Event log, report and experiments | `sar/logger`, `sar/tools` | append-only event log scored against ground truth; A/B runner | `pyzmq` (PUSH/PULL), `matplotlib` |
| 17 | Tests | `tests/` | unit tests + simulated-network consensus suite | `pytest` |

Language: Python 3.13. Everything runs on one machine; each node is its own process
and talks to the others only through network sockets.

---

## 1. Launcher and process model

**What it does.** Reads a scenario (YAML), starts every node as a separate process
(logger, world server, ground stations, operators, drones), runs the fault script
(kill, restart, isolate, cut, jam), publishes live faults and the mission clock on a
control channel, and stops everything at the end. `--set key=value` overrides any
setting.

**What we used.** `asyncio`, `subprocess`, PyYAML; a Windows job object so that child
processes die with the launcher; a runtime file every process reads at start
(ports, roster, mission start time).

**Caveats.**
- All processes run on one machine and bind to `127.0.0.1`. The design does not depend
  on that, but a multi-machine or container deployment is not implemented.
- The launcher is a single control point for the *experiment* (start, faults, clock).
  It is not part of the system under test: no node needs it to make decisions.
- Restarting a killed node starts a fresh process with a higher incarnation number; a
  restarted drone starts again at base.

## 2. Message bus and envelope

**What it does.** Every node publishes on its own socket and subscribes to every other
node; there is no central broker. Every message travels in an envelope with a unique id
(sender, sequence number), epoch, Lamport time, sender position, relay hops left and
retry number.

**What we used.** ZeroMQ PUB/SUB (`pyzmq`, asyncio sockets), `msgpack` serialisation, a
message registry built from Python dataclasses.

**Caveats.**
- Full mesh: every node connects to every other, so connections grow with N². Fine for
  tens of nodes, not for hundreds.
- PUB/SUB drops messages when a receiver's queue is full (high-water mark 10,000). We do
  not rely on the bus being reliable; that is the job of component 4.
- Messages are not encrypted or authenticated: any process on the machine could inject
  messages. A real system needs authenticated, encrypted links.

## 3. Radio emulator and fault injection

**What it does.** Decides for every received message whether it arrives, after which
delay and on which channel. Radio: delivery certain up to a range, falling to zero at a
maximum range; base packet loss; latency, jitter and a size term. Ground network
(stations and operators, and a drone docked at base): low latency. Faults: isolate a
node, cut one link, jam a circle on the map, kill and restart. A jam also raises the
noise a radio measures at its own position.

**What we used.** A receiver-side model: each receiver decides with a hash of (seed,
transmitter, receiver, message id, relay hop, retry number), so a run is reproducible and
every retry or relayed copy is an independent try.

**Caveats.**
- Simplified propagation: distance only. No terrain shadowing, multipath, interference
  between transmitters or bandwidth contention. Real links in rubble are worse and less
  predictable.
- The noise reading for jam detection is an honest stand-in for RSSI, but real jamming
  can be partial, intermittent or targeted at one frequency.
- Delivery is decided at the receiver, so a sender cannot "see" a busy channel (no
  carrier sense or collisions).

## 4. Reliable messaging

**What it does.** Important messages (sightings, coverage, sector done, job release) are
kept in an outbox and resent with exponential back-off (1 to 8 s) until acknowledged;
when the station changes, queued messages are re-addressed to the new leader. Duplicates
are dropped by message id. Drones relay messages toward the stations by a geographic rule.
A drone landed at base is plugged in (dock link) and sends its whole outbox at once.

**What we used.** An outbox with per-message timers, a bounded seen-set of message ids,
incarnation-based id ranges (a restarted node never reuses ids), a relay rule based on
distance to the nearest station, and a TTL on relayed copies.

**Caveats.**
- At-least-once delivery plus de-duplication, not exactly-once in general: receivers must
  be idempotent (ours are: sightings and coverage are add-only sets).
- The outbox lives in memory: a drone that crashes loses what it had not delivered.
  A real drone would keep it on flash storage.
- Store-and-forward trades loss for delay: during a long outage reports arrive many
  minutes late (95th percentile around 9 minutes in experiment 1).
- The relay rule is greedy (toward the station) and can fail around gaps; it is not a
  full routing protocol.
- The dock link assumes the base is reachable and the crew can plug drones in.

## 5. Failure detection

**What it does.** Nodes send heartbeats twice a second; a peer silent for 3 s is
suspected. Drones follow the station leader with the highest epoch. With jam detection,
a drone classifies its link as ok, jammed (no station heard and noise high), cut off (no
one heard, quiet channel) or no station (other drones heard). The station leader raises
one radio-jammed alert when its own channel is jammed or several drones fall silent
within a few seconds of each other while well inside radio range.

**What we used.** Fixed-timeout heartbeat detector; a sliding-window check for nodes
falling silent together.

**Caveats.**
- A timeout detector cannot tell a crashed node from a slow or out-of-range one
  (unavoidable in an asynchronous system). It is only a hint: correctness never depends
  on it (leases, epochs and Raft terms do).
- The timeout is fixed in real seconds. An adaptive (phi-accrual) detector was planned
  but not built.
- "Several drones silent together" could also be a shared failure that is not a jammer
  (a station antenna failing, for example).

## 6. Clocks

**What it does.** Mission time drives movement, battery, review delays, leases and
scripted faults. It runs on a shared timeline that the control center can pause or
speed up; every process applies the same timeline. Lamport clocks stamp events for
ordering.

**What we used.** A timeline (wall-clock base, mission-time base, speed) published on
the control channel; mission-time sleeps that wait out a pause.

**Caveats.**
- All processes share one machine's wall clock, so their clocks agree by construction.
  On separate machines this needs clock synchronisation (Cristian's algorithm was
  planned, not built). No correctness property depends on clocks agreeing: ordering
  comes from the consensus log and Lamport clocks.
- Network protocols (heartbeats, elections, retries) run in real seconds, so at a high
  clock speed they are slower *in mission terms*. Experiments therefore all use the same
  speed (x50).

## 7. World server and sensor model

**What it does.** Holds the ground truth: terrain, victims and decoys. Answers drones'
"sense this cell" requests with detections (position with error, confidence, appearance
signature, a 32 x 32 thermal-style image), and the bot operator's "is there a victim
here" question. Logs which object caused each detection, which is how every run is scored.

**What we used.** Voronoi-style terrain regions; victims placed by terrain likelihood
(POA); per-terrain detection probability (POD), false-alarm rate and position error;
randomness keyed by (seed, cell, mode, n-th pass) with separate streams for victims and
false alarms; images drawn from simple shapes (person, lump, spots) with blur and noise
by view quality. ZeroMQ DEALER/ROUTER for requests.

**Caveats.**
- The terrain numbers (POA, POD, false-alarm rates) are plausible values we chose, not
  calibrated from real detectors or real disasters.
- Victims do not move, and detections are independent between passes. Victims are not
  placed in groups, so the "boost near a confirmed victim" feature has nothing to gain
  in this world.
- The images are synthetic. They make the operator's job realistic in form, not in
  difficulty; a real detector's crops are harder to judge.
- The world server is one central process. That is fine because it stands in for
  physical reality, not for a system component.

## 8. Drone node

**What it does.** Asks for a job, flies there, searches it in a lawnmower pattern (or
hovers for a closer look), reports sightings and coverage, and repeats. Battery drains
in the air; when only the way home plus a reserve is left ("bingo"), it gives the rest
of the job back and flies home, queues for a battery swap and goes again. Link-loss
failsafe: keep searching the current job, fly toward base when work runs out. Jammed:
fly home to upload, break off a job to deliver a sighting held too long. Stops reporting
victims already confirmed. Ignores orders from an older leader epoch.

**What we used.** `asyncio` tasks; movement in half-cell sub-steps so results do not
depend on clock speed; a linear battery model.

**Caveats.**
- No flight dynamics, wind, altitude, obstacles or collision avoidance; drones are points.
- Battery drain is linear in time; real drain depends on speed, wind, payload and
  temperature.
- Detection, path planning and suppression run on the drone in a simplified form; a
  real drone runs a vision model on board.

## 9. Ground-station replication

**What it does.** Several ground stations keep the same mission state.
- Sector assignments, completions, verdicts and command decisions go through a
  replicated log: Raft (majority commit, elections, step-down without quorum) or
  primary-backup (fixed primary, ranked takeover, commit when reachable backups have it).
- Sightings and coverage are add-only sets that any station accepts and that stations
  exchange every second (anti-entropy), so they stay available during partitions.
- A non-leader forwards operations to the leader. With no leader reachable, verdicts are
  kept provisionally and merged later; entries a station must discard are re-submitted.
- Everything is written to disk and replayed after a restart. After every station has
  crashed, job progress (stored with coverage) and a recovery grace period stop searched
  work from being thrown away.

**What we used.** Our own Raft and primary-backup implementations on a shared replica
base class, a JSON Lines store per station, hash-chained checkpoints to compare replicas,
epoch fencing towards drones.

**Caveats.**
- Our Raft has no log compaction or snapshots: the log and the store grow for the whole
  mission and are replayed in full on restart. Fine for one mission, not for weeks.
- Membership is fixed (no adding or removing stations while running).
- Raft needs a majority: with 3 stations, losing 2 stops all decisions (we measured
  about 24 s per mission without a leader during elections). Primary-backup stays
  available but split-brains under partition (about 10 minutes and 17 overwritten
  decisions per mission in experiment 4; our merge rules repair them afterwards).
- Review claims and the battery-swap queue are leader-only soft state: lost on failover,
  rebuilt when operators and drones ask again.
- Merging provisional verdicts uses a domain rule (confirm wins, conflicts are flagged),
  not a general conflict-free data type.
- Not tested against a formal model (for example TLA+); safety rests on a 60-schedule
  random partition test and the experiments.

## 10. Deduplication and the review queue

**What it does.** Groups sightings that are probably the same object (close in position,
within 2.5 x the terrain's position error, and, optionally, similar appearance), so
operators review objects instead of individual sightings. Operators claim one object at a
time (a lease, so two people never review the same one); verdicts are compare-and-set
against what the operator saw. A new sighting near a rejected object comes back for a
recheck. Confirmed victims are broadcast to drones, which stop reporting them.

**What we used.** Single-linkage clustering with union-find, recomputed so the result
does not depend on arrival order; cosine similarity of signatures; cluster id = smallest
member id; decisions stored per sighting, separate from the clusters.

**Caveats.**
- Single linkage can chain: two objects joined through a third. Position-only clustering
  merged two different people twice in 10 seeds; adding the signature prevented it, but
  it is not a guarantee.
- Re-clustering after every sighting is fine for hundreds of sightings, not for many
  thousands; a real system would index by area.
- The signature is a simulated appearance vector, not a real re-identification model.
- Suppression on drones can hide a second person lying next to a confirmed victim if
  they also look alike.

## 11. Planning and job leases

**What it does.** Splits the area into jobs that fit one battery (halving pieces until
each can be flown from base and back). Hands jobs out as leases with a fencing token and
a deadline equal to the drone's battery limit, so the job of a lost drone comes back by
itself and late reports from an old lease are refused. Chooses the next job by the
chance of finding someone per minute of flying (POA x POD / time), with re-search of
areas still worth it; strategies greedy, sweep first and fixed grid. Commander priority
zones and "closer look" jobs feed into the same choice.

**What we used.** Search theory (Koopman): after a pass, a cell's probability becomes
POA x (1 - POD), which is order-independent so replicas agree without coordination. The
leader puts the full job definition and deadline into the log, so every replica applies
the same thing.

**Caveats.**
- Greedy, not optimal: it picks the best next job for one drone and does not plan the
  whole fleet together.
- It is only as good as the POA map. On a small map the order hardly mattered (about +1
  victim); it mattered on a map too big to cover (+22-30%). Sweep first did at least as
  well as greedy and leaves no area unsearched, so we recommend it.
- Battery-based lease deadlines assume the reported battery is honest; a drone that
  lies or misreports breaks the guarantee.
- Jobs are rectangles; real areas follow streets, buildings and rivers.

## 12. Battery swap queue

**What it does.** One swap point at base, first come first served; a drone waits its
turn before swapping. Launch can be all at once or staggered by one swap time.

**What we used.** A FIFO queue held by the leader station, rebuilt from drones' repeated
requests after a failover; turns end on mission time, so a pause does not end anyone's turn.

**Caveats.**
- No crew size, spare-battery count or charging time (kept simple on purpose).
- With no station reachable the crew swaps anyway, so the queue order is not guaranteed
  then.
- Every landing is a swap; with jam detection that meant more swaps and fewer
  drone-minutes searching (next improvement: swap only when the battery cannot fly a
  useful job).

## 13. Chain of command

**What it does.** Roles from a roster (commander, analyst, observer). Command decisions
(priority zones, handover, acknowledging alerts, settling disputed verdicts) go through
the replicated log and are permission-checked when applied, so every station accepts and
refuses the same commands even if command changed hands in between. Handover needs the
other person to accept. If the commander goes silent, the leader offers command to the
next person present (acting commander). Every action, including refusals, is in the
audit trail.

**What we used.** A replicated command state machine; presence messages from every
person's terminal, re-broadcast by stations.

**Caveats.**
- No authentication: anyone can type any name in the web UI. Roles are enforced, but
  identity is not.
- Command actions need a reachable leader (consistency first). A team cut off from the
  others cannot appoint its own acting commander; their actions wait.
- Absence is judged from a fixed timeout, so a commander on a bad connection can lose
  command.

## 14. Operators (bots)

**What it does.** The bot analyst claims objects, waits a review time and decides; the
commander bot accepts offers, acknowledges alerts, settles conflicts and runs scripted
commands. They let experiments run without people.

**What we used.** The same network messages a person's terminal uses.

**Caveats.**
- The bot analyst judges against ground truth with a fixed accuracy (95%), so it is far
  better than a person at judging images and never tires. Review numbers measure the
  system's workload, not human performance.
- The commander bot settles every disputed verdict as "confirmed" (policy: a possible
  person is checked on the ground).

## 15. Web interfaces

**What it does.**
- Control center (one per run): the true picture against what the stations believe,
  fault injection, kill and restart, pause and clock speed, event feed, live metrics.
- Operator UI (one per station): map with drones, jobs and probability layer; review
  with thermal crops and a reference card; drones, stations and command tabs. Each
  station shows its own copy of the state, so during a partition two screens can differ.

**What we used.** FastAPI and uvicorn inside the station or launcher process, WebSocket
updates once a second, plain HTML, CSS and canvas (no front-end framework), dark theme.

**Caveats.**
- No login or access control, and plain HTTP; meant for a local demo only.
- The control center shows ground truth, which no real operator would have; it is an
  experiment tool, not an operations screen.
- Full state is sent every second, which is fine for this map size but would need
  incremental updates for a large mission.

## 16. Event log, report and experiment runner

**What it does.** Every node pushes events to one logger that writes an append-only
`events.jsonl` per run. The report scores a run against ground truth (victims detected
and confirmed, duplicates, lost messages, leaders over time, lost decisions, battery and
planning numbers). The experiment runner runs variants x seeds in parallel on separate
ports and writes tables, CSVs and charts.

**What we used.** ZeroMQ PUSH/PULL to the logger, JSON Lines, Python `statistics`,
matplotlib for charts.

**Caveats.**
- The logger is a single observer process; events sent while it is overloaded or after
  shutdown can be missing, and a hard stop can cut the last line (the reader skips it).
  It is a measurement tool, not part of the system.
- 3-10 seeds per experiment, single machine, clock x50. Results show direction and size,
  not statistical significance. Some numbers vary more between seeds than between
  variants; RESULTS.md says where.
- Experiments 1-6 were measured before the dock link existed. At base the radio was
  already near perfect, so only the radio-loss experiment could change slightly.

## 17. Tests

**What it does.** 93 automated tests: messages, world determinism, planning and leases,
transport and faults, messaging, review and dedup, command rules, clocks, jamming, the
experiment runner, and a consensus suite that runs Raft and primary-backup over a
simulated network with partitions and crashes.

**What we used.** pytest; a deterministic simulated network for consensus; a 60-schedule
random partition and crash fuzz for Raft (run ad hoc).

**Caveats.**
- Most tests check components alone; whole-system behaviour is checked by the scenario
  runs and experiments, not by automated end-to-end tests.
- The fuzz checks safety (no two different committed entries at the same index) on
  random schedules; it is not a proof.

---

## Cross-cutting caveats

- **One machine.** Real deployment needs separate hardware, clock synchronisation,
  authenticated and encrypted links, and real radios.
- **Simulation fidelity.** Terrain, detection rates, battery and radio are simplified
  models with chosen numbers. Comparisons between designs are meaningful; absolute
  numbers (for example "17 of 25 victims") are not predictions.
- **Security** was out of scope: no authentication anywhere, so a malicious node or user
  could send false sightings, verdicts or commands.
- **Not covered:** moving victims, ground rescue teams, real drone autopilots (PX4,
  ArduPilot) and real vision models; the design leaves room for them (separate world
  server, swappable sensor, config-selected components).
