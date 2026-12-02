# Build status and decisions (handoff notes)

Living notes for whoever continues the build. Every component and its settings are in
[SETTINGS.md](SETTINGS.md). This file records what is built, what was decided
while building (some of it differs from or adds to the original design), measured
results, and what comes next.

## How to work with it

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m sar.launcher.run scenarios/demo.yaml
```

`demo.yaml` runs everything slowly (20 real minutes) with the operator UI on every station:
http://127.0.0.1:8080/ (gs-1), 8081 (gs-2), 8082 (gs-3). Type your name as `commander`
(you start in command) or `analyst`. Close the commander's page and within ~10 s the
leader offers command to the bot ic-2 (acting commander).

- Every run serves the **control center** at http://127.0.0.1:8090/ (faults, kill/restart, observer view).
- `--set key.path=value` overrides any scenario value; `--name x` suffixes the run name;
  `--set base_port=5650` lets runs go in parallel (control center then on 8091).
- Results: `runs/<time>_<name>/summary.json`, `events.jsonl`, `logs/`, `state/` (station logs).
- The report (`sar/tools/report.py`) scores everything against ground truth from the world server's `detection` events.

## Done

| Step | Summary | Scenario |
| --- | --- | --- |
| 1 | Minimum loop: world server, drones, station, bot operator, logger, launcher | `step1.yaml`, `step1_high_fa.yaml` |
| 2 | Emulated radio (receiver-side link model), scripted faults, relay, outbox with acks/retries, failure detector, lost-link failsafe | `step2.yaml` |
| 3 | Dedup (derived clusters), review queue with claim leases and compare-and-set, drone-side suppression of known victims, decoys, evidence thumbnails, web review UI | `step3.yaml`, `step3_demo.yaml` |
| — | Control center: live faults, kill/restart, observer dashboard; launcher job object | any |
| 4 | Replicated stations: Raft and primary-backup, forwarding to the leader, anti-entropy for sightings/coverage, provisional verdicts, orphan merge, persistence and recovery | `step4.yaml` |
| 5 | Sortie-sized jobs, leases with fencing tokens and battery deadlines, leftover jobs, revoke, lost-aircraft alert, POA x POD tasking with re-search, boost near confirmed victims, inspect jobs | `step5.yaml` |
| 7 | Chain of command: roster and roles, permissions checked at apply time, handover with acceptance, succession to an acting IC when the IC is silent, priority zones, lost-aircraft alerts and acknowledgement, conflict settling, audit trail; commander bot | `step7.yaml` |
| UI | Dark theme for both pages. Operator UI per station (each station's own view): map with terrain or remaining-probability layer, jobs, drone trails, zones; tabs Review (with closer look), Drones (battery, job progress, lease), Stations (replication, peers, jobs, swap queue), Command (IC, offers with accept/decline, alerts, disputed verdicts, zones, handover, audit trail) | `demo.yaml` |
| 6 | Battery drain in the air, bingo (way home + reserve), swap queue at base (one at a time, first come first served), naive vs staggered launch, leftover work first | `step6.yaml` |
| 9 | Lost-progress fix: job progress stored with coverage (survives every station restarting), recovery grace for a new leader, late progress accepted, releases held for the next leader. Radio-denial contingency: jam detection on drones (noise + silence) and stations (radio_jammed alert), fly home to upload, dock link at base, break off a job to report old sightings | `stations_down.yaml`, `jam_full.yaml`, `jam_temp.yaml` |

Tests: 99 passing (`tests/`), including a simulated-network consensus suite and a 60-schedule Raft fuzz (run ad hoc).

## Decisions made while building (beyond or different from the document)

**Simulation**
- World randomness depends on (seed, cell, mode, n-th pass), not on which drone flew: assignment timing varies between runs and must not change what is found. Victim and false-alarm rolls use separate streams.
- Default false-alarm rates were halved (avg ~1.1% per pass); `step1_high_fa.yaml` keeps the old ones as a stress test. Transit passes have half the detection *and* half the false-alarm rate.
- **Decoys**: fixed look-alike objects detected on every pass (POD x 0.6), so repeat false alarms exist. Thumbnails: person shape (victim), round lump (decoy), random blob (one-off).
- Evidence crops are simulated 32 x 32 thermal images (person = head, body, limbs in a random pose; decoy = warm lump without limbs; one-off = scattered small spots). Poor views (low terrain POD) lower contrast and blur them. The UI shows them in an ironbow palette with a reference card (`/api/examples`). Tests that only count detections switch image drawing off (`sensor.make_thumbs`).
- Bot operator judges against ground truth with radius = 2.5 x terrain sigma (fixed radius misjudged forest).
- `planner.passes` (grid planner only) queues every sector again at half priority: the step-1 stand-in for re-search.
- Steps 1-4 scenarios now say `battery: {enabled: false}` and `planner.kind: grid` (static strategy), so their measured numbers still reproduce.

**Messaging and radio**
- Envelope carries `hop` (relaying transmitter) and `attempt` (retry number); loss is decided per (transmitter, receiver, msg, ttl, attempt), so retries and relayed copies are independent tries.
- Relay rule is geographic (toward/away from a station), not flooding.
- Message, sighting and sensing counters start at `incarnation x 10^9`, so a restarted node never reuses ids (otherwise its messages are dropped as duplicates).
- Node subclasses must not reuse the attribute name `seen` (it once silently broke delivery; the node now refuses to start).

**Review**
- Operators **pull** work (claim one cluster at a time); the bot works sequentially, so backlog shows as queue wait.
- Near-rejected objects come back as low-priority **recheck**, never dropped.
- Verdicts are stored as a decisions map (sighting -> decision), separate from sightings, so a replicated decision can arrive before its sighting.
- Merged verdicts never refuse: fill undecided, record conflicts, **confirm wins**.

**Replication (step 4)**
- Sightings and coverage: add-only sets, accepted by any station, synced by anti-entropy (AP). Assignments, completions, verdicts: the replicated log (CP). Claims: leader-only soft state (lost on failover).
- Any station accepts operations; a non-leader **forwards** to the leader; with no leader reachable, verdicts become **provisional** and are merged later. Sector operations wait instead.
- Entries a station must discard (orphans) are re-submitted as merged commands (verdicts, completions); assignments are dropped.
- Drones and bots follow the leader with the highest epoch from station heartbeats; drones ignore assignments from an older epoch; queued messages are re-addressed to the new leader (same msg_id).
- Bots can be pinned to a station (`station: gs-2`), like an analyst at that terminal.
- Raft leader steps down when it cannot reach a majority. Primary-backup commits once every *reachable* backup has the entry.
- Station state persists to `runs/<run>/state/<station>.jsonl` and is replayed on restart.

**Planning (step 5)**
- Sortie planner halves the area until each piece fits one battery from base (and `max_cells`). On the 1 km map all pieces end up ~150 cells; the distance effect only shows on larger maps (tested on 1 x 4 km).
- Jobs need not fit whole: a job is offered if the drone can do at least `min_search_s` of it and get home. The drone searches until bingo and gives the rest back. (Whole-job fitting wasted ~40% of each battery.)
- The leader puts everything replicas need into the command (job definition for new jobs, lease deadline), so applying is deterministic; the *choice* uses the leader's own POA map (AP data), which is fine because only the leader chooses.
- Lease = (drone, token, deadline). Token: a counter in the replicated pool, +1 per assignment. Deadline = assignment + battery left + grace: by then the drone is certainly down, so no renewals. The drone also turns back early enough to be home before the deadline (a lease holder stops before expiry).
- Expiry puts the job back from the last progress the stations heard in telemetry. If the drone is suspected at expiry: `lost_aircraft` alert.
- Old tokens are refused (completion, release). A late completion is accepted only while nobody else holds the job. Revoke is sent only on positive evidence (newer lease, job done, expired), never because the leader has not applied an assignment yet, and never for a lease the drone closed itself.
- Strategies: greedy (re-search competes with first-pass work by POA x POD / time), sweep_first, static (old). Inspect jobs are created by the leader for clusters in recheck/conflict and cancelled when decided.
- Victims are placed by POA but not in groups, so the boost near confirmed victims has little to find in this world; that is honest and goes into the trade-offs.

**Battery (step 6)**
- No landing-pad leases (user decision): multirotors land anywhere; the real limit is the crew swapping batteries. Swaps are a FIFO queue at base, one at a time, held by the leader as soft state (drones repeat their request, so a new leader rebuilds it). With no station reachable, the crew swaps anyway.
- Predictive relief dropped: with a fixed fleet it needs an idle standby drone. Instead, work a drone gave back gets `leftover_boost` priority.
- Battery drains whenever the drone is in the air, including hovering while waiting for an answer; a drone with no answer heads home instead of hovering.

**Chain of command (step 7)**
- Command state lives in the replicated log, so every permission is checked when the command is *applied*: a command submitted just before a handover commits is refused on every station alike (unit test; seen in the run as ic-1's zone refused after handing over).
- Handover is two-step (offer, accept); the old IC keeps command until the other accepts.
- Succession: presence messages (every person, twice a second) reach every station; the leader offers command to the next present person in the succession list when the IC is silent for `absence_timeout_real_s`. Accepting makes them acting IC. Absence is soft state; the offer and acceptance are in the log.
- Analysts' verdicts are refused at apply if the person is not an analyst or commander. Empty roster = no checks (steps 1-6).
- Priority zones multiply the value of cells in the zone (POA x POD x weight) in the leader's tasking.
- Conflicting verdicts: the commander bot settles them as confirmed (policy: a possible person is checked by a ground team).
- Command actions need a leader (CP). With no leader reachable they wait: no "acting commander for a cut-off team" (dropped to keep it simple; a trade-off to mention).
- With no roster, anyone may take command actions (the UI works in old scenarios).
- UI people send presence every 2 s; the station re-broadcasts it, so the leader can judge the IC's absence wherever the IC's terminal is.

**Recovery and radio denial (step 9)**
- Bug found by killing every station at once (15 min) and restarting them (30 min): the
  new leader expired leases whose deadline had passed during the outage and put the jobs
  back at cell 0, so ~170 cells searched before the crash were searched again. Causes:
  last progress lived in memory only; the leader expired leases at once; a late release
  was refused (lease no longer valid) or, arriving before any leader existed, acked and
  dropped. The same loss happened in a 15-minute full jam (78 cells).
- Fixes: (1) `Coverage` carries (job, token, progress); coverage is stored on disk and
  spread by anti-entropy, so progress survives a restart of every station. (2) A new
  leader expires no lease for a recovery grace (failure-detector timeout + 2 job-request
  retries, ~7 s real), like an NFS lock server after a restart. (3) Late progress: a
  report for a closed lease still moves the job's restart point forward while nobody
  holds the job (it only ever moves forward, so a stale report cannot undo anything);
  for a few seconds after a drone that lost a lease is heard again, the leader does not
  hand that job to another drone, so the original drone's report wins the race.
  (4) A release that arrives with no leader is queued as provisional work, because the
  station has already acked it. Measured by `progress_lost_cells` in the report.
- Radio denial. Drones classify their link: ok / jammed (no station heard and their own
  radio measures a raised noise floor) / cut_off (no station, no other drone, quiet
  channel) / no_station (other drones heard). The noise reading is the emulator's honest
  stand-in for RSSI: a node only measures its own position, so a drone outside a jam
  that cannot reach someone inside hears silence, not noise.
- Dock link: a drone landed at base is plugged in (cable / crew laptop) and talks to the
  stations over the ground network, which a jam cannot block (an isolation fault still
  does). On docking it sends its whole outbox at once instead of waiting out the back-off.
  This turns "no radio at all" into "the mission goes on one sortie at a time".
- Jammed or cut off with no job: fly straight home (no hovering while asking). Jammed
  while searching: keep searching, but break off (giving the rest back, like bingo) to
  upload a sighting held longer than `jam.report_within_s` (default 10 min).
  Contingency off = `--set jam.detect=false --set jam.dock_link=false`.
- Stations: the leader raises one `radio_jammed` alert (replicated, like lost aircraft)
  when its own channel is jammed or at least 2 drones fall silent within 3 s of each
  other while last heard well inside radio range (drones flying out of range together
  are not a jam), and clears it when the radio is back. Because a live drone now docks
  and closes its lease before the deadline, a lease that still expires during a jam is
  real evidence of a lost aircraft; the alert says it happened during a jam.
- Failsafe landing now swaps the battery before the next job (it used to fly the next
  job on what was left).
- The dock link is on by default. Results in `results/experiments` for experiments 1-6
  were measured before it existed; at base the radio was already near perfect (stations
  within 60 m), so only the radio-loss experiment could move slightly.

## Measured so far (single runs, seed 42; step 8 will add seeds)

- Step 2 (faults): without acks 15/47 sightings never arrived and the station's coverage view was 67%; with acks 2/42 lost, worst delay 13 mission minutes.
- Step 3: with drone suppression off, no dedup put the same victim in front of operators 11 times; full dedup 2. Zero wrong merges, zero wrong suppressions.
- Step 4 (same fault script): Raft (3) had 10 s with two leaders (isolated leader stepping down), 0 committed entries lost, replicas consistent. Primary-backup (2) had **653 s with two leaders** and **7 committed entries overwritten** (re-submitted and merged). Commit latency ~31 ms both.
- Step 5 (4 drones, 3 stations, drone-3 killed mid-search at 6.7 min, drone-2 isolated 7 min): greedy POA x POD tasking found 16/25 victims, half of them by 58 min; the old fixed grid (`--set planner.kind=grid --set planner.strategy=static`) found 13, half by 73 min, but covered more ground (97% vs 90%): re-search of likely areas versus covering everything once. The dead drone's lease expired at its battery deadline, 65 unsearched cells went back to the pool, `lost_aircraft` raised; no other lease expired, 0 revokes, replicas consistent.
- Step 7: the scripted story ran as planned: zone at 10 min (the next three jobs went into or next to it), handover offered at 25 min and accepted at 26, ic-1's later zone refused at apply, ic-2 killed at 40 min, command offered to ic-1 and accepted as acting IC at 43. Lost-aircraft alert acknowledged 38 s after it was raised. 0 errors, replicas consistent.
- Step 6 (5 drones, 4-min swaps): naive launch: swap queue peaked at 4, longest wait 15 min, 5.1 min with no drone searching. Staggered: longest wait 2 min, queue peak 1, never without a searching drone. Victims found similar on one seed (17 vs 18).

- Step 9 (5 seeds, `jam` and `jam_report` experiments): permanent full jam from 15 min:
  no contingency 6.6 victims confirmed, 36% coverage, 3.6 false lost-aircraft alerts;
  dock link only 17.2, 99%, 0; detect + dock link 17.6, 100%, 0, one radio-jammed alert.
  Detection searched 18 fewer drone-minutes than the dock link alone because drones come
  home sooner and every landing is a battery swap (next improvement: swap only when
  needed). Breaking off after 2 min halves report delay (p95 459 to 247 s) but costs a
  quarter of search time. All stations down 15-30 min: 169 searched cells thrown away
  before the fix, 0 after.

**Experiments (step 8)**
- `python -m sar.tools.experiments` runs 12 experiments x variants x seeds at clock x50 (fleet at x25), into `results/experiments/` (runs.csv, summary.md, charts): 290 missions in total (10 seeds, 5 for jam, jam_report and fleet). Findings and trade-offs: [RESULTS.md](RESULTS.md).
- The runner spaces out mission start-ups (4 real s apart), gives each mission a head start, and throws away and reruns any mission whose stations (or, for fleet, every process) were ready later than 60 mission seconds: on an overloaded laptop a late start silently shortens the mission.
- Runs are seeded but not bit-for-bit repeatable: every node is its own process on a real-time clock, so scheduling moves timings slightly. Rerunning one mission (messaging, seed 42) twice gave coverage 89.2% and 91.6% against 88.9% stored. Compare means and ranges, not single runs.
- Results measured on older code: messaging, radio_loss, dedup, tasking and launch ran on 24 Nov, before the jam contingency, the lost-progress fix and pre-vote. Their scenarios have no station faults and no jam, so the conclusions hold; exact numbers would move slightly on a rerun.
- Mission clock is pausable and its speed adjustable from the control center (timeline published on the control channel; network protocols keep real time). Drone movement uses half-cell sub-steps so results do not depend on clock speed.

**Raft pre-vote, lease cap and load (step 10)**
- Raft pre-vote and leader stickiness (Ongaro's thesis, 9.6), both on by default
  (`consensus.pre_vote`, `consensus.leader_stickiness`): a station that only lost its link
  to the leader can no longer raise the term and depose it. Experiment `prevote`: highest
  term 6.7 to 2.2, no decision lost either way; the price is a slower real failover.
- Optional lease cap (`planner.lease_job_factor`, off by default): lease life =
  min(battery left, factor x (job + flight home)). Experiment `lease_cap`: a lost drone's
  job comes back ~3 minutes sooner at 1.5 x, but leases are taken from live drones more
  often and coverage drops. Kept off: the battery deadline is never wrong.
- Every process reports its load in `node_stats` (messages in and out, bytes, CPU,
  event-loop lag every 100 ms). Experiment `fleet` (2 to 12 drones): the computers keep
  up; people reviewing and the one swap point are the bottleneck.
- The control center recomputes live metrics at most every 20 x the time the last
  computation took, so a long mission does not slow it down.
- Operator UI deep links for demos: `?tab=drones|stations|command`, `?claim=1`.

## Next

Not done from the design: Cristian clock sync (single machine so far), multi-machine/docker
deployment (sockets bind 127.0.0.1), phi-accrual detector, authentication, log compaction
and changing the set of stations. Very large maps stall: at 900 x 900 cells the
stations' first map request timed out and the planner made hundreds of thousands of tiny
jobs. Experiments use at most 75 x 75 cells (1.5 km).
