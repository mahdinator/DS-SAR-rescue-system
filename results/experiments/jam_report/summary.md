## Jammed: finish the job, or break off to report?

**Question.** How long should a jammed drone hold a sighting before it stops searching to deliver it?

Scenario `scenarios/jam_full.yaml`, seeds 42, 43, 44, 45, 46. Mean over seeds, range in brackets.

| Measure | finish the job | break off after 10 min | break off after 2 min |
|---|---|---|---|
| Delivery delay, median (s) | 174 (144-241) | 183 (137-253) | 103 (58-148) |
| Delivery delay, 95th pct (s) | 459 (455-469) | 473 (454-507) | 247 (212-306) |
| Jobs broken off to report | 0.0 | 0.4 (0.0-2.0) | 18.4 (17.0-20.0) |
| Drone-minutes searching | 192 (186-198) | 191 (184-194) | 140 (135-144) |
| Victims detected | 19.2 (17.0-23.0) | 19.2 (17.0-23.0) | 17.4 (13.0-22.0) |
| Victims confirmed | 18.2 (17.0-21.0) | 17.6 (15.0-21.0) | 16.0 (11.0-21.0) |

![Jammed: finish the job, or break off to report?](chart.png)
