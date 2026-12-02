## Fleet size: more drones, and does the system keep up?

**Question.** On a map too big to cover, how much do more drones find, and do the stations, the network and the people keep up as the fleet grows?

Scenario `scenarios/step5.yaml`, seeds 42, 43, 44, 45, 46. Mean over seeds, range in brackets.

| Measure | 2 drones | 4 drones | 8 drones | 12 drones |
|---|---|---|---|---|
| Victims detected | 16.4 (14.0-19.0) | 27.4 (26.0-30.0) | 39.8 (34.0-43.0) | 45.6 (44.0-47.0) |
| Victims confirmed | 14.8 (11.0-18.0) | 24.4 (23.0-26.0) | 35.8 (32.0-41.0) | 36.8 (34.0-42.0) |
| Coverage (%) | 40.4 (38.1-41.8) | 66.2 (62.5-68.2) | 91.9 (85.8-99.0) | 99 (98-100) |
| Longest swap wait (s) | 45.9 (42.0-48.4) | 95 (73-108) | 136 (89-168) | 336 (270-410) |
| Review queue wait, median (s) | 32.1 (27.2-36.4) | 37.6 (34.7-44.9) | 57.4 (50.5-61.8) | 58.8 (50.9-67.1) |
| Objects still waiting for review at the end | 0.2 (0.0-1.0) | 3.0 (0.0-9.0) | 38.6 (23.0-46.0) | 100 (90-109) |
| Messages in per station (per s) | 53.2 (51.6-54.1) | 84.8 (82.4-89.1) | 201 (177-238) | 412 (309-488) |
| Messages in per drone (per s) | 59.1 (57.6-59.9) | 90.4 (88.2-93.5) | 204 (181-238) | 410 (313-481) |
| Messages sent, all nodes (per s) | 68.6 (66.6-69.6) | 102 (100-106) | 223 (198-262) | 440 (334-516) |
| Station CPU (% of a core) | 4.1 (3.7-4.8) | 5.8 (5.4-6.8) | 9.9 (8.9-11.2) | 17.2 (15.0-19.4) |
| CPU cores used, all nodes | 0.3 (0.2-0.3) | 0.5 (0.4-0.5) | 1.0 (0.9-1.1) | 2.2 (1.9-2.5) |
| Station loop lag, 95th pct (ms) | 13.0 (12.5-14.0) | 14.5 (14.4-14.8) | 24.2 (19.7-28.4) | 77.1 (56.1-98.2) |
| Station loop lag, worst (ms) | 33 (14-103) | 41 (16-106) | 78 (38-109) | 198 (101-349) |
| Commit latency (ms) | 31.2 (31.2-31.3) | 31.2 (31.1-31.4) | 30.1 (28.4-30.8) | 21.6 (20.2-23.1) |
| Commit latency, 95th pct (ms) | 33.3 (32.7-33.8) | 33.6 (32.9-34.5) | 33.9 (32.9-35.3) | 33.3 (32.4-34.5) |
| Delivery delay, median (s) | 52 (1-180) | 12.5 (1.8-28.9) | 7.6 (1.9-27.6) | 2.4 (2.1-3.0) |
| Time without a leader (mission s) | 0.0 | 0.0 | 0.0 | 0.0 |
| Sightings never delivered | 3.0 (1.0-5.0) | 4.6 (2.0-7.0) | 11.2 (2.0-22.0) | 8.8 (3.0-15.0) |
| Errors logged | 0.0 | 0.0 | 0.0 | 0.0 |

![Fleet size: more drones, and does the system keep up?](chart.png)
