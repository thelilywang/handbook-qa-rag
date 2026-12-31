# Benchmark before the retry change

Run once on 2026-12-30, 00:26 to 00:32 Taipei time: ten questions, three rounds. A failed main-model
call went to the fallback model after 0.5 s, whatever the reason. Token use was not recorded.

## Output of `scripts/benchmark.py`

27 answered requests, 3 skipped, model: gemini-3.1-flash-lite, gemini-3.5-flash-lite

| Step | p50 | p95 | Share of p50 total |
|---|---|---|---|
| embed | 406 ms | 548 ms | 11% |
| search | 15 ms | 42 ms | 0% |
| generate | 3229 ms | 9196 ms | 90% |
| total | 3607 ms | 9585 ms | 100% |

## All 30 requests, from the app log

The script then counted only answered requests, so this part was worked out from the log below.

| Step | p50 | p95 |
|---|---|---|
| embed | 397 ms | 548 ms |
| search | 15 ms | 42 ms |
| generate | 3438 ms | 12263 ms |
| total | 3957 ms | 12644 ms |

Answered: 27 of 30 (90%). The main model failed on 6 requests (five HTTP 503, one timeout).
The fallback was used for all 6 and answered 3.

| Status | Model | embed ms | search ms | generate ms | total ms |
|---|---|---|---|---|---|
| answered | gemini-3.5-flash-lite | 472.5 | 49.7 | 4024.1 | 4547.4 |
| answered | gemini-3.5-flash-lite | 418.1 | 42.4 | 4084.2 | 4545.1 |
| passages_only | None | 355.9 | 19.6 | 12263.1 | 12643.7 |
| answered | gemini-3.5-flash-lite | 416.4 | 15.1 | 1367.9 | 1799.6 |
| answered | gemini-3.5-flash-lite | 451.3 | 8.9 | 2038.8 | 2499.2 |
| answered | gemini-3.5-flash-lite | 360.6 | 16.7 | 3229.4 | 3606.9 |
| answered | gemini-3.5-flash-lite | 352.1 | 19.4 | 977.5 | 1349.1 |
| answered | gemini-3.5-flash-lite | 417.1 | 11.4 | 996.6 | 1425.2 |
| answered | gemini-3.5-flash-lite | 425.4 | 15.6 | 5593.2 | 6034.4 |
| answered | gemini-3.5-flash-lite | 365.6 | 10.8 | 5440.1 | 5816.6 |
| answered | gemini-3.5-flash-lite | 368.3 | 27.9 | 913.3 | 1309.6 |
| answered | gemini-3.5-flash-lite | 375.8 | 5.3 | 897.9 | 1279.1 |
| answered | gemini-3.5-flash-lite | 353.0 | 10.1 | 3609.4 | 3972.7 |
| answered | gemini-3.5-flash-lite | 358.4 | 16.3 | 964.5 | 1339.4 |
| answered | gemini-3.5-flash-lite | 333.0 | 18.4 | 3208.1 | 3559.7 |
| answered | gemini-3.1-flash-lite | 356.3 | 25.0 | 20522.3 | 20904.0 |
| answered | gemini-3.5-flash-lite | 356.2 | 10.7 | 6255.2 | 6623.3 |
| answered | gemini-3.5-flash-lite | 639.7 | 10.1 | 3361.1 | 4011.0 |
| answered | gemini-3.5-flash-lite | 328.3 | 8.4 | 1161.9 | 1498.7 |
| answered | gemini-3.5-flash-lite | 410.8 | 13.4 | 3515.9 | 3940.4 |
| answered | gemini-3.1-flash-lite | 326.1 | 9.2 | 2076.4 | 2411.8 |
| answered | gemini-3.5-flash-lite | 457.8 | 15.8 | 744.8 | 1218.7 |
| passages_only | None | 388.5 | 10.0 | 11243.2 | 11642.4 |
| answered | gemini-3.5-flash-lite | 547.5 | 9.3 | 8661.2 | 9218.2 |
| answered | gemini-3.5-flash-lite | 457.2 | 15.3 | 1142.3 | 1615.9 |
| answered | gemini-3.1-flash-lite | 405.8 | 15.9 | 5260.6 | 5682.6 |
| answered | gemini-3.5-flash-lite | 379.5 | 9.2 | 9196.1 | 9585.1 |
| passages_only | None | 420.9 | 12.6 | 11285.3 | 11720.4 |
| answered | gemini-3.5-flash-lite | 482.9 | 16.0 | 634.2 | 1133.3 |
| answered | gemini-3.5-flash-lite | 502.6 | 19.8 | 8624.9 | 9147.5 |
