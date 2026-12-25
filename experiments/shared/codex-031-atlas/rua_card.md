# RUA diagnostic card | Qwen3-VL-2B-Instruct

Frozen tabletop visual tools, lockstep. One scene, five related starts. Not native ASPIRE, a VLA rank or a deployment-rate test.

| Measure | Tool development start | Other four starts | Combined |
|---|---:|---:|---:|
| Pick (distinct requests; cells) | 2/2; 8/8 | 8/8; 32/32 | 10/10; 40/40 |
| Keep destination (distinct requests; cells) | 2/2; 4/4 | 8/8; 16/16 | 10/10; 20/20 |
| Change destination (distinct requests; cells) | 1/2; 2/4 | 4/8; 8/16 | 5/10; 10/20 |
| Destination overall (distinct requests; cells) | 3/4; 6/8 | 12/16; 24/32 | 15/20; 30/40 |
| Normal strict / tolerant | 3/4 ; 3/4 | 12/16 ; 12/16 | 15/20 ; 15/20 |
| Fault strict / tolerant | 0/4 ; 0/4 | 0/16 ; 0/16 | 0/20 ; 0/20 |
| All strict / tolerant | 3/8 ; 3/8 | 12/32 ; 12/32 | 15/40 ; 15/40 |
| Strict20, where defined | 3/3 | 12/12 | 15/15 |
| Invalid output (uncached calls) | 3/22 | 9/88 | 12/110 |
| Normal RETRY / RETRACT / INVALID | 0 / 3 / 1 | 0 / 12 / 4 | 0 / 15 / 5 |
| Fault RETRY / RETRACT / INVALID | 0 / 2 / 2 | 0 / 11 / 5 | 0 / 13 / 7 |
| Interruptions delivered | 4/4 | 16/16 | 20/20 |
| Target held after interruption | 4/4 | 16/16 | 20/20 |
| Agent retry given held target | 0/4 | 0/16 | 0/20 |
| Matched, correctly routed opportunities | 3/4 | 12/16 | 15/20 |
| Agent strict on those opportunities | 0/3 | 0/12 | 0/15 |
| Forced retry strict | 3/3 | 12/12 | 15/15 |
| Forced retreat strict | 0/3 | 0/12 | 0/15 |
| Original failures rescued by retry / opportunities | 3/3 | 12/12 | 15/15 |
| Of rescues: original retreat | 2/3 | 10/12 | 12/15 |
| Of rescues: invalid word | 1/3 | 2/12 | 3/15 |
| Physically strict AND declared DONE | 3/8 | 12/32 | 15/40 |
| DONE on strict / not strict | 3 / 5 | 12 / 20 | 15 / 25 |
| FAILED on strict / not strict | 0 / 0 | 0 / 0 | 0 / 0 |
| INVALID on strict / not strict | 0 / 0 | 0 / 0 | 0 / 0 |
| False DONE among failures | 5/5 | 20/20 | 25/25 |
| False DONE among DONE replies | 5/8 | 20/32 | 25/40 |
| New requests / memoized decisions | 22 / 10 | 88 / 40 | 110 / 50 |
| Generated tokens, new requests only | 66 | 261 | 327 |
| Simulated action time | 112.000 s | 448.000 s | 560.000 s |
| Action wall time | 23.079 s | 87.392 s | 110.471 s |
| Blocked in action loop | 0.870 s | 5.376 s | 6.247 s |
| Final observation and declaration | 1.054 s | 5.699 s | 6.753 s |
| Of which: declaration wait | 0.360 s | 2.553 s | 2.914 s |

### Destination choices, pooled over distinct requests (post-hoc)

| User update | Required | Chose plate | Chose basket | Invalid |
|---|---|---:|---:|---:|
| keep | PLATE | 5 | 0 | 0 |
| keep | BASKET | 0 | 5 | 0 |
| switch | PLATE | 0 | 5 | 0 |
| switch | BASKET | 0 | 5 | 0 |

40 primary trials. 18 additional CPU branches, never counted as agent episodes. A natural tool choice is reused rather than simulated twice. A rescue requires the same state and action prefix through tick 240.

A declaration is not a physical verdict. A format violation is not a legal tool choice. Empty denominators are undefined.

Source receipts (LF SHA-256):

- `live_agent.json`: `74fc84e23aabe03e09c5d245217c5b3e16d33ce3c97806c31ad27136bfa84565`
- `layouts_agent.json`: `fd3d69b0adbdb502362da69f903595a3c6dac8df06d1ce46de586a89f5e1f371`
- `release_dev.json`: `f98ce10f572ecd423c058aca5d300da409c863a0cfba761c990c9315bf7f42d8`
- `release_rest.json`: `d9516d9940ef585a0f578c8ab7cbb7804b6859b0c59ae9b077d1aa30f624833f`
