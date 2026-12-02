# Experiment results and what they mean

Twelve experiments, each a design decision tested as an A/B comparison: same scenario,
one setting changed, ten seeds (42-51), five (42-46) for jam, jam_report and fleet
(each seed is a different map, different victim positions and different random rolls),
290 missions in all. Every number is measured against ground truth from the event log.
Full tables, per-run data and charts:
[results/experiments/README.md](../results/experiments/README.md).

Reproduce (clock x50, fleet x25; 8-12 missions at a time on a 16-core laptop showed no
timing effects; finished runs are reused, so adding seeds only runs the new ones):

```powershell
.venv\Scripts\python -m sar.tools.experiments messaging radio_loss dedup replication prevote tasking tasking_large launch lease_cap --seeds 10 --parallel 8
.venv\Scripts\python -m sar.tools.experiments jam jam_report fleet --seeds 5 --parallel 2
```

Numbers are the mean over the seeds. Where the spread between seeds is larger than
the difference between variants, it says so. Running 8 missions at once did not disturb
the timing: in every 3-station scenario without station faults, each run had exactly
one election and no time without a leader.

**Repeatability.** A seed fixes the map, the victims and every random roll, but each
mission runs as separate processes on a real-time clock, so a rerun of the same seed
gives slightly different numbers (one mission rerun twice: coverage 89.2% and 91.6%
against 88.9% stored; delivery-delay 95th percentile, which hangs on a few late
sightings, moved most). The conclusions rest on means and ranges over the seeds.
Experiments 1, 2, 3, 5 and 6 were measured before the jam contingency, the lost-progress
fix and Raft pre-vote were added; their scenarios have no station faults and no jam, so the
conclusions hold, but a rerun on today's code would move the numbers slightly.

---

## 1. Acknowledgements and retries (messaging)

| | no acks | acks + retries |
|---|---|---|
| Sightings never delivered (of ~49) | **14.4** | **0.6** |
| Station's coverage view | 68% | 91% |
| Delivery delay, 95th percentile | 3.9 s | 528 s |
| Victims confirmed | 10.6 | 13.6 |

**Finding.** Without acknowledgements, over a quarter of all sightings and a third of
the coverage reports are lost when links fail (isolation, jamming, a dead drone). With
acks, retries and store-and-forward, almost everything arrives, and 3 more victims per
mission get confirmed.

**Trade-off.** The 95th-percentile delay *rises* from seconds to about nine minutes.
That is not acks making things slower: without acks the messages sent during an outage
are simply lost, so only the fast ones are counted. With acks they wait in the outbox
and arrive when the link comes back. A late sighting beats a lost one: the person is
still there.

## 2. Worse radio (radio_loss)

| base packet loss | 2% | 15% | 30% |
|---|---|---|---|
| Retransmissions | 235 | 302 | 402 |
| Packets relayed | 1111 | 875 | 693 |
| Sightings never delivered | 0.7 | 2.1 | 1.7 |
| Delivery delay, median | 2.1 s | 7.8 s | 13.7 s |
| Victims confirmed | 14.1 | 12.8 | 11.6 |

**Finding.** Retries absorb most of the loss: retransmissions rise by 70%, the median
delay grows from 2 to 14 s, and only about 2 of ~49 sightings are lost even at 30%.
Relaying falls because fewer relayed copies get through. Slightly fewer victims are
confirmed, because sightings reach the operators later.

**Limit.** The 95th-percentile delay (not shown) varies more between seeds than between
loss levels: this scenario's scripted outages (a 5-minute isolation, a jam) dominate
the worst cases, not the background loss.

## 3. Deduplication (dedup)

Drone-side suppression of known victims was switched off, so this compares the
station's clustering alone.

| | none | position | position + signature |
|---|---|---|---|
| Operator reviews | 129 | **105** | 116 |
| Same victim reviewed again | 14.5 | 1.1 | 1.2 |
| Two people merged into one | 0 | **2 cases** in 10 seeds | **0** |

**Finding.** Clustering removes almost all repeat reviews of the same victim (14.5 to
about 1) and cuts operator work by 10-20%.

**Trade-off.** Position alone saves the most work but twice merged two different people
into one object: one of them would never have been reviewed separately. Adding the
appearance signature prevented that in every seed, at the cost of about 11 more reviews.
For SAR the safer choice wins: an extra review costs half a minute, a hidden person can
cost a life. Repeat reviews of the same decoy stay (~9) by design: something seen again
near a rejected object comes back for a recheck instead of being silently dropped.

## 4. Replication: Raft vs primary-backup (replication)

Same fault script: a station cut off for 6 minutes, a station crashing and restarting,
the link between two stations breaking.

| | Raft (3 stations) | primary-backup (2) | primary-backup (3) |
|---|---|---|---|
| Time with two leaders | 12 s | **580 s** | **444 s** |
| Time without a leader | 24 s | 29 s | 118 s (0-462) |
| Committed decisions overwritten | **0** | **17** | **19** |
| Verdict conflicts | 0 | 0.3 | 4.8 |
| Replicas disagreeing at the end | 0 | 0 | 0 |
| Commit latency | 30 ms | 30 ms | 31 ms |

**Finding.** Primary-backup has a split brain of nearly 10 minutes in every seed: when
the two stations cannot hear each other, each acts as primary, and 17 decisions that had
been reported as committed are later overwritten. Our merge rules re-apply them, so the
replicas agree in the end and nothing is silently lost, but that is repair after the
damage. Raft never loses a committed decision: a station can only commit with a
majority (2 of 3), so a cut-off station cannot. Its brief "two leaders" is an old leader
that has not yet noticed it lost its majority; it can no longer commit anything.

**Trade-off (CAP in practice).** Raft pays with about 24 s per mission without any
leader, during elections: it chooses consistency over availability. Primary-backup is
not more available in this script (about 29 s while the restarted station takes over)
and is inconsistent under partition. Same commit latency: the safety costs nothing in
normal operation, only a third station.

**Does a third station fix primary-backup? No.** With three stations, primary-backup still
had two primaries for about 7 minutes per mission and overwrote 19 committed decisions,
with more verdict conflicts (4.8) and, on some maps, long stretches with no primary at all
(up to almost 8 minutes). The extra machine does not help because primary-backup never
asks a majority: a backup that stops hearing the primary takes over on its own, and a
primary that can reach nobody keeps committing alone. Raft's safety comes from the
majority rule, not from the number of machines. Primary-backup is the common, simpler
design (one main station and a standby, often switched by hand); it handles a crash
well, and its weakness is a broken link between stations that both keep running, which
is exactly what this fault script contains.

## 5. Where to search next (tasking)

| | greedy (POA x POD) | sweep first | fixed grid |
|---|---|---|---|
| Victims detected (of 25) | 16.9 | 16.4 | 16.1 |
| Minutes to detect half | 54.7 | 53.5 | 58.3 |
| Coverage | 92% | 99% | 97% |

Seed by seed, greedy found more victims than the grid in 7 of 10 seeds (fewer in 3);
sweep first in 4 of 10 (same in 3, fewer in 3).

**Finding (weak on this map).** On the 1 km x 1 km map the order of search hardly
matters: about one more person on average, and not on every seed. With three seeds it
had looked like +2; ten seeds showed most of that was the particular maps. The reason is
the map size: four drones cover nearly the whole area within the mission whatever order
they fly, so every strategy ends up searching almost everywhere.

### 5b. A map too big to cover (tasking_large)

Same drones and mission length on 1.5 km x 1.5 km (2.25 times the area, victims and
decoys scaled to keep the same density: 56 victims). Now only about half the area can
be searched in time, as in a real disaster.

| | greedy (POA x POD) | sweep first | fixed grid |
|---|---|---|---|
| Victims detected (of 56) | 21.2 | **21.7** | 16.1 |
| Victims confirmed | 17.7 | **18.4** | 12.6 |
| Coverage | 50% | 51% | 43% |

Seed by seed, both probability-driven strategies found more people than the grid in
9 of 10 seeds (fewer in 1).

*Measurement note.* The first version of this experiment ran 12 missions at once, which
overloaded the machine: in 24 of 30 runs the stations started 4-5 mission minutes late. Those
runs were discarded and rerun; the runner now staggers start-ups, retries any run whose
stations start late, and refuses to count one. The numbers above are from clean runs.

**Finding (strong).** When the area is bigger than the flight time, searching the
likely, easy-to-search places first finds **about a third more people** (+5.1 to +5.6), and the
gap grows the longer the mission runs (curve). This is the situation real teams face,
and the main argument for POA x POD tasking.

**Trade-off.** Greedy re-searches rubble before finishing unlikely areas; on both maps
sweep first did at least as well and leaves no area unsearched, so it is our
recommendation. Both depend on the estimate of where people are being right: a person
in an "unlikely" field is found late either way, which is why the commander can paint
priority zones from what the ground teams know.

## 6. Battery swaps: naive vs staggered launch (launch)

| | naive | staggered |
|---|---|---|
| Longest swap wait | **762 s** (13 min) | 235 s (4 min) |
| Most drones queued at once | 3.6 | 1.3 |
| Minutes with no drone searching | **6.0** | **0** |
| Victims detected | 19.2 | 19.2 |

**Finding.** Drones launched together run low together and queue at the single swap
point: one waits 13 minutes, and for 6 minutes nobody searches at all. This held on all
ten seeds. Spreading take-offs by one swap time removes the queue and the gaps.

**Trade-off.** The same number of victims is found by the end: staggering starts later
(fewer people in the first 20 minutes) and catches up. Its value is continuity: there is
always a drone in the air, which matters for keeping eyes on an area, not for the total.

## 7. A jammer over the whole area that never stops (jam)

From minute 15 to the end, no radio link works anywhere on the map, base included.
Five seeds (42-46), clock x50.

| | no contingency | dock link only | detect + dock link |
|---|---|---|---|
| Victims confirmed (of 25) | **6.6** | 17.2 | **17.6** |
| Coverage | 36% | 99% | 100% |
| Drone-minutes searching | 54 | 211 | 193 |
| Minutes with no drone searching | 65 | 2.9 | 2.4 |
| Lost-aircraft alerts (all false) | 3.6 | 0 | 0 |
| Radio-jammed alerts | 0 | 0 | 1 |
| Searched cells thrown away | 0 | 0 | 0 |

**Finding.** Without a contingency the mission ends when the jam starts: drones finish
their job, land and wait, and the commander is told three or four aircraft are lost
when they are sitting at base. With the dock link (a drone landed at base is plugged
into the ground network) the mission goes on one sortie at a time with no radio at
all: every landing uploads everything the drone holds and fetches its next job. It
finds as many people as an unjammed mission (17-18). Because a live drone now closes
its lease before the deadline, no false lost-aircraft alert is raised.

**What detection adds.** Not more victims: the dock link alone does almost all of it.
Detection gives the commander one "radio jammed" alert with its cause, and stops drones
hovering while they ask for a job that cannot come. It also showed a weakness: home
sooner means more landings, and every landing is a battery swap (128 against 111 in
five seeds), so detection searched 18 fewer drone-minutes. **Improvement:** swap only
when the battery cannot fly a useful job.

**Sightings never delivered (6-8 in every variant)** are sightings still in a drone's
outbox when the run stops: a drone at the far edge of the map, or in the air between
uploads. With the contingency they arrive at the next landing; without it, never.

**Limit.** The dock link assumes the base itself is reachable and the crew can plug
drones in. Live reports are lost while drones are in the air: a sighting waits until
the next landing (see 8).

## 8. Jammed: finish the job, or break off to report? (jam_report)

Same permanent jam. A jammed drone holding a sighting longer than a limit stops
searching, gives the rest of its job back and flies home to deliver it.

| | finish the job | break off after 10 min | break off after 2 min |
|---|---|---|---|
| Delivery delay, median | 174 s | 183 s | **103 s** |
| Delivery delay, 95th pct | 459 s | 473 s | **247 s** |
| Jobs broken off to report | 0 | 0.4 | 18.4 |
| Drone-minutes searching | 192 | 191 | **140** |
| Victims confirmed | 18.2 | 17.6 | 16.0 |

**Finding.** Breaking off after 2 minutes halves the time before an operator sees a
sighting (95th percentile 459 to 247 s), but costs a quarter of the search time and
about two confirmed victims, because every early return is transit and a battery swap.
With 10 minutes it almost never triggers: on this map a jammed drone is home within
about 8 minutes anyway.

**Trade-off.** Latency of reports against area searched. A team waiting to dispatch
ground rescuers wants the short limit; a team still trying to find anyone wants the
long one. The default is 10 minutes, a safety net that rarely costs search time.

## 4b. Raft with pre-vote and leader stickiness (prevote)

Same fault script as experiment 4 (a station cut off for 6 minutes, a station killed and
restarted, the link between two stations cut), Raft with three stations, ten seeds.

| | standard Raft | pre-vote + stickiness |
|---|---|---|
| Highest term reached | 6.7 (up to 12) | **2.2** |
| Elections | 2.9 | 2.0 |
| Time without a leader (mission s) | 27 | 53 |
| Committed decisions overwritten | 0 | 0 |
| Victims confirmed | 17.4 | 17.7 |

**What the extensions do.** With standard Raft, a station that only lost its link to the
leader keeps timing out and raising the term; each higher term forces the leader to step
down and be re-elected. With pre-vote it first asks whether it could win, and with
stickiness the others refuse while they still hear a working leader, so it cannot disrupt
anything. The term stayed at 1 in four of ten missions (it never did with standard Raft).

**Trade-off.** Genuine failovers get slower. Pre-vote adds a round of messages before every
real election, and stickiness makes stations wait out the election timeout after the last
heartbeat. At clock x50 the extra 27 mission seconds are about half a real second per
mission. Safety is identical (no decision lost either way). The extensions buy stability
under a flaky link at the price of a slightly slower takeover when a leader really dies;
we keep them on because a flaky link between command-post computers is the more common case.

A cut-off station that cannot become leader also cannot forward to the leader, so its
operators' verdicts are kept provisionally (0.4 per mission) until the link returns.

## 4c. Lease length: battery only, or capped by the job (lease_cap)

`step5.yaml`: 4 drones, 3 stations, drone-3 killed at minute 7, drone-2 out of contact
for 7 minutes from minute 40. Ten seeds. The cap makes a lease last
min(battery left, factor x (job + flight home)).

| | battery only | cap 2 x job | cap 1.5 x job |
|---|---|---|---|
| Lost drone's job waited (mission s) | 1059 | 1039 | **867** |
| Leases expired from a live drone | **0.2** | 0.4 | 0.5 |
| Victims detected | **17.0** | 15.8 | 14.1 |
| Coverage (%) | **93.7** | 90.5 | 81.1 |

**What it shows.** A tighter lease frees a crashed drone's job about 3 minutes sooner,
but it also takes jobs from drones that are still flying (out of contact, or slower than
planned), and their work is then searched twice. Coverage and victims found fall.
**Decision.** Keep the battery deadline (cap off): it is never wrong about a live drone.

## 9. All stations down, and the lost-progress bug it revealed

Every station crashed at minute 15 and restarted at minute 30 (`stations_down.yaml`).
No committed decision or sighting was lost; drones kept searching their jobs and waited
at base. But the first run showed **169 searched cells thrown away**: the new leader
expired leases whose deadline had passed during the outage and put those jobs back at
cell 0, because the drones' last progress lived only in memory. The same bug cost
78 cells in a 15-minute full jam. After the fix (progress stored with coverage on disk,
a recovery grace period for a new leader, late progress accepted while nobody holds the
job), the same runs throw away 0 cells and jobs restart where their drones stopped
(cells 80 and 90 instead of 0). Single runs, seed 42; the report's `progress_lost_cells`
measures it in every run.

## 10. Fleet size: more drones, and does the system keep up? (fleet)

The 1.5 km map of experiment 5b (56 victims), no scripted faults, staggered launch,
2 / 4 / 8 / 12 drones, 3 stations, 2 bot analysts (30 s per review). Five seeds (42-46),
clock x25, two missions at a time. Every process now reports its own load: messages
received, CPU, and how late its event loop wakes up (if a station falls behind, every
message waits that long). Rates are per real second over the second half of the
mission. Every process started before the mission clock (checked in every run).

| | 2 drones | 4 drones | 8 drones | 12 drones |
|---|---|---|---|---|
| Victims detected (of 56) | 16.4 | 27.4 | 39.8 | 45.6 |
| Victims confirmed | 14.8 | 24.4 | 35.8 | **36.8** |
| Coverage | 40% | 66% | 92% | 99% |
| Objects still waiting for review at the end | 0.2 | 3.0 | 38.6 | **100** |
| Longest wait for a battery swap | 46 s | 95 s | 136 s | **336 s** |
| Messages received per station (per s) | 53 | 85 | 201 | 412 |
| Station CPU (% of one core) | 4% | 6% | 10% | 17% |
| Station event-loop lag, 95th pct | 13 ms | 15 ms | 24 ms | **77 ms** |
| Raft commit time, 95th pct | 33 ms | 34 ms | 34 ms | 33 ms |
| Time without a leader, errors | 0, 0 | 0, 0 | 0, 0 | 0, 0 |

**Finding 1: more drones find more people, with diminishing returns.** Going from 2 to 4
and from 4 to 8 drones each adds about 12 victims detected; going from 8 to 12 adds
about 6, because 8 drones already cover 92% of the map. Past that point, more drones
mostly search the same ground again.

**Finding 2: the people are the bottleneck, not the computers.** From 8 to 12 drones,
6 more victims are detected but only 1 more is confirmed: 100 objects are still waiting
for the two analysts at the end of the mission (39 with 8 drones). The battery crew is
the second bottleneck: the longest wait for a swap grows from 1.5 to almost 6 minutes.
A larger fleet needs more analysts and a second swap point, not faster software.

**Finding 3: the stations keep up, but the first strain is visible.** Commit time stays
at about 33 ms, no station lost its leader and no error was logged at any size; a
station uses at most 17% of one CPU core. But traffic grows faster than the fleet:
three times the drones (4 to 12) means about five times the messages per station,
because every node hears every other node (full mesh), and drones relay for each
other. The event-loop lag shows it: about 15 ms up to 4 drones (that is the Windows
timer tick, the floor), 24 ms at 8, 77 ms at 12 (worst moment 0.2-0.35 s). That is
still far below the 1-2 s election timeout and the 3 s failure detector, so nothing
breaks, but it is the trend that would break first.

**Trade-off and limit.** The full mesh is simple and has no single point of failure,
but its cost grows with the square of the fleet. Extrapolating the lag, a few dozen
drones on one station computer would start to delay heartbeats and trigger false
elections; a large fleet would need drones to talk only to stations and their
neighbours (or a hierarchy of stations). All processes ran on one laptop (about 2 CPU
cores per 12-drone mission), so this measures the design on one machine, not a real
radio network.

*Measurement note.* Windows starts Python processes about 2 s apart, so a 12-drone
mission needs about a minute before every process is up; this experiment waits 75 s and
refuses any run where a process started late. The same check revealed that some runs
of experiment 5b started their last process up to 10 mission minutes late (the runner
only checked the stations there); all three strategies were affected alike, but those
numbers are noisier than they should be.

---

## How these map to the problems we set out to solve

| Problem | Mechanism | Evidence |
|---|---|---|
| Radio link failure | acks + retries + store-and-forward, relay, failsafe | Exp. 1 and 2: strong |
| Duplicate sightings | clustering by position + signature, suppression of known victims | Exp. 3: strong |
| Ground station removal | Raft replication, forwarding, provisional verdicts | Exp. 4: strong |
| Area distribution | sortie-sized jobs, leases, POA x POD tasking | Exp. 5b: strong when the area exceeds flight time |
| Lost drone's work | lease to the battery deadline, fencing tokens | Exp. 4c: a shorter lease is faster but takes jobs from live drones |
| Battery | bingo, swap queue, staggered launch, leftover work | Exp. 6: strong |
| Radio jamming (no radio at all) | jam detection, dock link at base, upload trips, radio-jammed alert | Exp. 7 and 8: strong |
| Every station down at once | state on disk, recovery grace, progress with coverage, late progress | Section 9: single runs |
| Fleet size (load) | full mesh, Raft, two analysts, one swap point | Exp. 10: computers keep up to 12 drones; people and swaps are the bottleneck |
