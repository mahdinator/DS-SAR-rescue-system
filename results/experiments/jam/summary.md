## A jammer over the whole area that never stops

**Question.** Can the mission go on with no radio at all, and what does each part of the contingency add?

Scenario `scenarios/jam_full.yaml`, seeds 42, 43, 44, 45, 46. Mean over seeds, range in brackets.

| Measure | no contingency | dock link only | detect + dock link |
|---|---|---|---|
| Victims confirmed | 6.6 (4.0-11.0) | 17.2 (14.0-20.0) | 17.6 (15.0-21.0) |
| Coverage (%) | 36.1 (31.5-43.9) | 99 (94-100) | 100 |
| Drone-minutes searching | 54.4 (43.0-60.1) | 211 (202-217) | 193 (190-198) |
| Minutes with no drone searching | 65.1 (63.9-65.9) | 2.9 (0.0-4.2) | 2.4 (0.0-4.6) |
| Sightings never delivered | 6.6 (1.0-13.0) | 7.6 (0.0-14.0) | 6.2 (2.0-12.0) |
| Lost-aircraft alerts | 3.6 (3.0-4.0) | 0.0 | 0.0 |
| Radio-jammed alerts | 0.0 | 0.0 | 1.0 |
| Searched cells thrown away | 0.0 | 0.0 | 0.0 |

![A jammer over the whole area that never stops](chart.png)

![Victims found over time](curve.png)
