# main_haiku W1 truncation re-score (free, from cached responses)

From analyze_cached run 49430114152 (scripts/truncation.py). Nominal items, repeated prompts included. Caps: 400 for raw-table arms and H5 ids, 300 for schema, 2000 for H5 prose.

| strategy | size | output | n | cap | acc as scored | truncated | acc on non-truncated | complete-answer out tokens p50 / p95 / max |
|---|---|---|---|---|---|---|---|---|
| full:csv | 50 | ids | 80 | 400 | 0.53 | 0 (0%) | 0.53 (n=80) | 32 / 170 / 170 |
| full:csv | 200 | ids | 80 | 400 | 0.51 | 9 (11%) | 0.52 (n=71) | 139 / 322 / 322 |
| full:csv | 50 | plain | 24 | 400 | 0.96 | 0 (0%) | 0.96 (n=24) | 118 / 384 / 384 |
| full:csv | 200 | plain | 24 | 400 | 0.42 | 8 (33%) | 0.62 (n=16) | 100 / 397 / 397 |
| full:csv | 800 | plain | 24 | 400 | 0.25 | 18 (75%) | 1.00 (n=6) | 74 / 86 / 86 |
| full:csv | 2000 | plain | 400 | 400 | 0.27 | 299 (75%) | 0.96 (n=101) | 64 / 94 / 317 |
| full:json | 50 | plain | 24 | 400 | 0.96 | 0 (0%) | 0.96 (n=24) | 127 / 296 / 297 |
| full:json | 200 | plain | 24 | 400 | 0.42 | 13 (54%) | 0.73 (n=11) | 60 / 355 / 355 |
| full:json | 800 | plain | 24 | 400 | 0.25 | 17 (71%) | 0.86 (n=7) | 49 / 364 / 364 |
| rag:8 | 50 | plain | 24 | 400 | 1.00 | 0 (0%) | 1.00 (n=24) | 102 / 317 / 317 |
| rag:8 | 200 | plain | 24 | 400 | 0.96 | 0 (0%) | 0.96 (n=24) | 69 / 213 / 228 |
| rag:8 | 800 | plain | 24 | 400 | 0.25 | 0 (0%) | 0.25 (n=24) | 70 / 215 / 215 |
| schema | 50 | plain | 24 | 300 | 1.00 | 0 (0%) | 1.00 (n=24) | 59 / 63 / 63 |
| schema | 200 | plain | 24 | 300 | 1.00 | 0 (0%) | 1.00 (n=24) | 60 / 63 / 63 |
| schema | 800 | plain | 24 | 300 | 1.00 | 0 (0%) | 1.00 (n=24) | 61 / 63 / 64 |
| schema | 2000 | plain | 400 | 300 | 1.00 | 0 (0%) | 1.00 (n=400) | 59 / 63 / 64 |
| full:csv | 50 | prose | 80 | 2000 | 0.76 | 0 (0%) | 0.76 (n=80) | 533 / 619 / 619 |
| full:csv | 200 | prose | 80 | 2000 | 0.57 | 0 (0%) | 0.57 (n=80) | 777 / 1305 / 1305 |
