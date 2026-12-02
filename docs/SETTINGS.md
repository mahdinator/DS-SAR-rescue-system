# Components, their settings and the scenarios that exercise them

Every setting lives in one place: `DEFAULTS` in `sar/common/config.py`. A scenario file
(`scenarios/*.yaml`) only lists what it changes; everything else keeps its default.
Any setting can also be changed for one run from the command line:

```powershell
.venv\Scripts\python -m sar.launcher.run scenarios/step5.yaml --set drones.count=6 --set radio.loss=0.2
```

Two kinds of time appear in setting names:
- **mission seconds** (no suffix): simulated time; they pause and speed up with the mission clock.
- **real seconds** (`_real_s`): wall-clock time; used by the network protocols (heartbeats,
  timeouts, retries), which keep running while the mission is paused.

---

## 0. The scenarios

| Scenario | What it shows | Main components exercised |
|---|---|---|
| `step1.yaml` | Minimum loop: perfect radio, one station, one analyst | world, drones, station, review |
| `step1_high_fa.yaml` | Same, with twice the false alarms | sensor, review workload |
| `step2.yaml` | Real radio + faults: a drone isolated, an area jammed, a drone killed | radio, reliable messaging, failure detector, failsafe |
| `step3.yaml` | Two searches of the area + 30 decoys: lots of duplicates | deduplication, review queue |
| `step3_demo.yaml` | Slow version of step 3 with the operator UI on | review UI |
| `step4.yaml` | 3 stations; one cut off, one killed and restarted, one link cut | replication (Raft / primary-backup) |
| `step5.yaml` | Battery, leases, smart tasking; a drone killed mid-search, one isolated | planning, leases, battery |
| `step6.yaml` | 5 drones, 4-minute battery swaps, no faults | swap queue, launch policy |
| `step7.yaml` | Two commanders and two analysts; zone, handover, refused command, succession | chain of command |
| `stations_down.yaml` | Every station crashes at 15 min and restarts at 30 min | recovery, lease grace, progress on disk |
| `jam_full.yaml` | The whole map jammed from 15 min to the end | jam detection, dock link |
| `jam_temp.yaml` | The whole map jammed from 15 to 30 min | jam detection, recovery after the jam |
| `demo.yaml` | Everything on, slow, operator UI on every station, you can log in | all (for the live demo) |

The step 1-4 scenarios switch the battery off and use the old fixed grid, so their
measured numbers still reproduce.

---

## 1. Run settings (launcher)

| Setting | Default | What it does |
|---|---|---|
| `name` | scenario | Run name; the folder is `runs/<time>_<name>` |
| `seed` | 1 | Random seed: changes the map, victim positions and every random roll |
| `duration_s` | 120 | How long the run lasts, in real seconds at the scenario's speed |
| `speedup` | 20 | Mission seconds per real second (x25 means 1 real second = 25 mission seconds) |
| `startup_delay_s` | 4 | Real seconds between starting the processes and starting the mission |
| `base_port` | 5550 | First network port; give parallel runs different values (5650, 5750...) |
| `control.enabled` / `control.port` | true / auto | Serve the control center (port 8090 + (base_port - 5550) / 100) |

Command line: `--set key=value`, `--name x` (adds to the run name), `--no-control`,
`--run-dir path`, `--duration s`. In the control center you can pause (space) and pick a
speed from x1 to x100 while running.

## 2. World and camera (simulated reality)

| Setting | Default | What it does |
|---|---|---|
| `world.width_cells`, `height_cells` | 50 x 50 | Map size in cells |
| `world.cell_m` | 20 | Cell size in metres (50 x 20 m = a 1 km map) |
| `world.regions` | 18 | Number of terrain patches |
| `world.terrain_mix` | rubble 12%, buildings 15%, road 15%, forest 20%, field 30%, water 8% | Share of each terrain |
| `world.victims` | 25 | Number of people to find (placed more often where POA is high) |
| `world.decoys` | 0 | Debris that looks like a person and is seen again on every pass |
| `world.decoy_pod_factor` | 0.6 | Decoys are detected at this fraction of the terrain's POD |
| `world.signature_dims`, `signature_noise` | 16, 0.35 | Appearance vector length and how noisy each observation of it is |
| `world.transit_pod_factor`, `transit_pfa_factor` | 0.5, 0.5 | Flying over at transit speed sees half as much (and half the false alarms) |
| `world.inspect_pod_factor` | 1.8 | A "closer look" hover sees 1.8 x better (at most 98%) |
| `terrain.<type>.poa` | rubble 1.0 ... water 0.2 | How likely a person is to be there (relative) |
| `terrain.<type>.pod` | rubble 0.40, field 0.90 | Chance one pass spots a person who is there |
| `terrain.<type>.pfa` | 0.005-0.02 | Chance of a false alarm per pass |
| `terrain.<type>.sigma` | 3-12 m | Position error of a sighting |
| `base.x`, `base.y` | 500, 10 | Where drones take off, land and swap batteries |

Scenarios: every one; `step1_high_fa` doubles `pfa`, `step3` adds decoys.

## 3. Radio emulator and faults

| Setting | Default | What it does |
|---|---|---|
| `radio.enabled` | true | false = perfect links (step 1 behaviour) |
| `radio.loss` | 0.02 | Base packet loss on every radio link |
| `radio.drone.r0_m` / `rmax_m` | 300 / 600 | Drone radio: certain delivery up to 300 m, none beyond 600 m |
| `radio.groundstation.r0_m` / `rmax_m` | 500 / 900 | Station antenna (a link uses the better of its two ends) |
| `radio.latency_ms`, `jitter_ms` | 20, 10 | Radio delay (real milliseconds) |
| `radio.bytes_per_ms` | 250 | Bandwidth (about 2 Mbit/s): big messages take longer |
| `ground.latency_ms` | 2 | Delay on the ground network (stations, operators, docked drones) |

**Faults** (`faults:` list, times in mission seconds; `duration` optional = until the end):

| Fault | Example | Effect |
|---|---|---|
| isolate / blackout | `{t: 900, duration: 300, isolate: [drone-2]}` | Node hears nothing and is heard by no one (process keeps running) |
| cut | `{t: 2700, duration: 360, cut: [gs-1, gs-2]}` | Only the link between these two breaks |
| jam | `{t: 1500, duration: 300, jam: {x: 500, y: 500, radius_m: 250}}` | No radio in or out of the circle; raises the noise drones measure there |
| kill | `{t: 1800, kill: gs-2}` | Process crashes |
| restart | `{t: 2100, restart: gs-2}` | Start it again (it recovers from disk) |

The control center adds the same faults live (plus a global loss slider).
Scenarios: `step2`, `step4`, `step5`, `stations_down`, `jam_full`, `jam_temp`.

## 4. Reliable messaging and relay

| Setting | Default | What it does |
|---|---|---|
| `messaging.reliable` | true | false = no acks, no retries (for comparison) |
| `messaging.retry_real_s` / `retry_max_real_s` | 1 / 8 | Retry after 1 s, doubling up to 8 s, until acknowledged |
| `messaging.outbox_limit` | 10000 | Most messages a node keeps waiting |
| `radio.relay` | true | Drones pass messages on toward the stations |
| `radio.relay_ttl` | 3 | At most 3 relay hops |
| `radio.relay_margin_m` | 10 | A drone relays only if it is at least 10 m closer to a station |

Reliable (acked and retried): sightings, coverage reports, job done, job released.
Scenarios: `step2` (try `--set messaging.reliable=false`). Experiments: messaging, radio_loss.

## 5. Failure detection and jamming contingency

| Setting | Default | What it does |
|---|---|---|
| `heartbeat_real_s` | 0.5 | Every node says "I'm alive" twice a second |
| `failure_detector.timeout_real_s` | 3 | Silent for 3 s = suspected (a drone then counts as out of contact) |
| `jam.detect` | true | Drones read the noise on their channel; stations watch for drones going silent together |
| `jam.dock_link` | true | A drone landed at base talks to the stations by cable (jam-proof) |
| `jam.dock_radius_m` | 5 | How close to base counts as landed |
| `jam.report_within_s` | 600 | A jammed drone holding a sighting older than this breaks off to deliver it (null = finish the job first) |
| `jam.alert_min_drones` / `alert_window_real_s` | 2 / 3 | Radio-jammed alert when 2+ drones fall silent within 3 s while well inside range |

Scenarios: `jam_full`, `jam_temp` (compare `--set jam.detect=false --set jam.dock_link=false`).
Experiments: jam, jam_report.

## 6. Drones

| Setting | Default | What it does |
|---|---|---|
| `drones.count` | 3 | Fleet size |
| `drones.cruise_mps` / `search_mps` | 12 / 6 | Flying to a job vs searching (m/s, mission time) |
| `drones.telemetry_period_real_s` | 0.5 | How often a drone reports its position |
| `drones.coverage_period_real_s` | 1 | How often it reports which cells it searched |
| `drones.job_retry_real_s` | 2 | How long it waits for an answer before asking for work again |
| `drones.battery.enabled` | true | false = unlimited flight (steps 1-4) |
| `drones.battery.endurance_s` | 1200 | 20 minutes of flight |
| `drones.battery.reserve_s` | 120 | Always keep 2 minutes spare when heading home |
| `drones.battery.swap_s` | 120 | A battery swap at base takes 2 minutes |
| `drones.launch` | naive | naive = all take off together; staggered = one swap time apart |

Scenarios: all; battery from `step5`, launch policy in `step6`.

## 7. Ground stations and replication

| Setting | Default | What it does |
|---|---|---|
| `ground_stations.count` | 1 | Number of stations (3 for Raft to survive one failure) |
| `ground_stations.positions` | side by side at base | Where each station's antenna is |
| `consensus.kind` | raft | raft or primary_backup |
| `consensus.heartbeat_real_s` | 0.15 | Leader's heartbeat to the other stations |
| `consensus.election_timeout_real_s` | [1, 2] | A follower that hears no leader for 1-2 s (random) starts an election |
| `consensus.pre_vote` | true | Raft: a follower that times out first asks whether it could win before raising the term |
| `consensus.leader_stickiness` | true | Raft: a station that heard a working leader within the minimum election timeout refuses votes |
| `consensus.pb_takeover_real_s` | 1.5 | Primary-backup: a backup takes over after 1.5 s without the primary |
| `consensus.commit_timeout_real_s` | 2 | Give up waiting for a commit after 2 s (the decision is then kept provisionally) |
| `consensus.leader_timeout_real_s` | 2 | A station forwards to the leader only if it heard it in the last 2 s |
| `planner.recovery_grace_real_s` | auto (~7 s) | A new leader waits this long before taking jobs back from drones |

Scenarios: `step4` (try `--set consensus.kind=primary_backup --set ground_stations.count=2`),
`stations_down`. Experiments: replication, prevote.

## 8. Deduplication, review and known victims

| Setting | Default | What it does |
|---|---|---|
| `dedup.kind` | radius_signature | none / radius (position only) / radius_signature (position + appearance) |
| `dedup.link_sigmas` | 2.5 | Two sightings may be one object if within 2.5 x the terrain's position error |
| `dedup.signature_threshold` | 0.7 | ...and their appearance vectors are at least 70% similar |
| `review.claim_lease_real_s` | 30 | An operator holds an object for 30 s; then it goes back to the queue |
| `review.poll_real_s` | 0.5 | How often a bot analyst asks for work |
| `known_victims.broadcast_real_s` | 5 | Leader re-sends the list of confirmed victims every 5 s |
| `known_victims.suppress` | true | Drones stop reporting victims already confirmed |

Scenarios: `step3`, `step3_demo`. Experiment: dedup.

## 9. Planning, leases and tasking

| Setting | Default | What it does |
|---|---|---|
| `planner.kind` | sortie | sortie = jobs sized to one battery; grid = fixed squares |
| `planner.sector_cells` | 10 | Grid planner: square side in cells |
| `planner.passes` | 1 | Grid planner: how many times to queue every square |
| `planner.max_cells` | 200 | Sortie planner: largest job |
| `planner.fill` | 0.9 | Sortie planner: a job from base may use 90% of the battery budget |
| `planner.strategy` | greedy (sortie) / static (grid) | greedy = best chance of finding someone per minute, re-search allowed; sweep_first = cover everything once first; static = fixed order |
| `planner.lease_grace_s` | 60 | Lease deadline = assignment + battery left + 60 s |
| `planner.lease_job_factor` | none | If set, lease life = min(battery left, factor x (job + flight home)) |
| `planner.min_search_s` | 180 | Offer a job only if the drone can search it for at least 3 minutes |
| `planner.research.max_passes` / `stop_frac` | 4 / 0.1 | Search an area at most 4 times; stop when it is worth under 10% of the best |
| `planner.boost.factor` / `radius_m` | 0.5 / 80 | Cells within 80 m of a confirmed victim count 1.5 x |
| `planner.leftover_boost` | 0.5 | Work a drone had to give back counts 1.5 x (finished first) |
| `planner.inspect.enabled` / `hover_s` | true / 20 | Send a drone for a closer look at doubtful objects (recheck, conflict) |

Scenarios: `step5` (try `--set planner.strategy=sweep_first`, or
`--set planner.kind=grid --set planner.strategy=static`). Experiments: tasking, tasking_large, lease_cap, fleet.

## 10. Operators and chain of command

**Operators** (`operators:` list):

| Field | Example | What it does |
|---|---|---|
| `id`, `kind` | bot-1, bot | `bot` = analyst, `commander` = commander bot |
| `station` | gs-2 | Which station's terminal it works at (default: follows the leader) |
| `accuracy` | 0.95 | Bot analyst: chance its verdict is right |
| `delay_s` | 30 | Bot analyst: mission seconds per review |
| `match_sigmas` | 2.5 | Bot analyst: how close a real victim must be to count as "there" |
| `accept_delay_s`, `ack_delay_s` | 30, 20 | Commander bot: time to accept command / acknowledge an alert |

**Command** (`command:`):

| Setting | Default | What it does |
|---|---|---|
| `command.roster` | empty (no checks) | List of `{id, role}`: commander, analyst or observer |
| `command.initial` | none | Who starts in command |
| `command.succession` | empty | Who is offered command, in order, when the commander is silent |
| `command.absence_timeout_real_s` | 5 | Silent this long = absent |
| `command.script` | empty | `{t, by, action, args}`: actions a commander bot performs at mission time t (zone, transfer, ...) |

Scenarios: `step7`, `demo`. In `demo`, log in to the operator UI as `commander` or `analyst`.

## 11. Interfaces

| Setting | Default | What it does |
|---|---|---|
| `ui.enabled` | false | Serve an operator UI from every station |
| `ui.port` | 8080 | gs-1 on 8080, gs-2 on 8081, gs-3 on 8082 |

The control center (http://127.0.0.1:8090/) always runs unless `--no-control`.

## 12. Experiments

```powershell
.venv\Scripts\python -m sar.tools.experiments                       # all, 3 seeds, 4 at a time
.venv\Scripts\python -m sar.tools.experiments tasking --seeds 10 --parallel 12
.venv\Scripts\python -m sar.tools.experiments --report-only           # redraw tables and charts
```

| Option | Default | What it does |
|---|---|---|
| names | all | messaging, radio_loss, dedup, replication, prevote, tasking, tasking_large, launch, jam, jam_report, lease_cap, fleet |
| `--seeds` | 3 | Seeds per variant (finished runs are reused) |
| `--first-seed` | 42 | First seed |
| `--parallel` | 4 | Missions at once (8-12 fine on a 16-core laptop) |
| `--speed` | 50 | Mission clock speed; keep it the same within an experiment |

Output: `results/experiments/<name>/` (runs.csv, summary.md, chart.png, curve.png) and
`results/experiments/README.md`.
