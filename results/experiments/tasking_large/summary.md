## Where to search next, on a map too big to cover

**Question.** When four drones cannot cover the area in time, does searching the likely places first find more people?

Scenario `scenarios/step5.yaml`, seeds 42, 43, 44, 45, 46, 47, 48, 49, 50, 51. Mean over seeds, range in brackets.

| Measure | greedy (POA x POD) | sweep first | fixed grid |
|---|---|---|---|
| Victims detected | 21.2 (13.0-32.0) | 21.7 (17.0-33.0) | 16.1 (12.0-20.0) |
| Minutes to detect half | 79.2 | 69.5 | - |
| Coverage (%) | 49.6 (45.3-52.8) | 50.5 (45.8-56.4) | 43.4 (39.9-50.4) |
| Re-search jobs | 0.7 (0.0-3.0) | 0.0 | 0.0 |
| Victims confirmed | 17.7 (10.0-24.0) | 18.4 (11.0-31.0) | 12.6 (8.0-18.0) |

![Where to search next, on a map too big to cover](chart.png)

![Victims found over time](curve.png)
