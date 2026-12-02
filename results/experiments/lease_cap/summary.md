## Lease length: battery only, or capped by the job

**Question.** If a drone is lost early in a short job, how long does its area wait, and does a shorter lease ever take a job from a drone that is still working?

Scenario `scenarios/step5.yaml`, seeds 42, 43, 44, 45, 46, 47, 48, 49, 50, 51. Mean over seeds, range in brackets.

| Measure | battery only | cap 2 x job | cap 1.5 x job |
|---|---|---|---|
| Lost drone's job waited (mission s) | 1059 (999-1204) | 1039 (963-1259) | 867 (652-1056) |
| Lost drone's job reassigned after (mission s) | 1158 (1012-1642) | 1098 (1015-1358) | 1003 (851-1146) |
| Leases expired from a live drone | 0.2 (0.0-1.0) | 0.4 (0.0-1.0) | 0.5 (0.0-1.0) |
| Leases expired | 1.1 (1.0-2.0) | 1.1 (0.0-2.0) | 1.3 (1.0-2.0) |
| Victims detected | 17.0 (13.0-22.0) | 15.8 (12.0-20.0) | 14.1 (8.0-22.0) |
| Coverage (%) | 93.7 (86.1-97.9) | 90.5 (62.3-99.3) | 81.1 (42.4-95.7) |

![Lease length: battery only, or capped by the job](chart.png)
