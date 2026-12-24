# Stage 7 extension: 39 paired conditions on eight source tasks (20 Hz)

| Policy | Lock | 100 ms | 250 ms | Pace | Lost / gained | Δ pp [95% CI] | P50 / P95 ms | RTF | Starved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| OpenVLA-OFT | 9/39 | 16/39 | 15/39 | 16/39 | 0 / 7 | +17.9 [+7.1, +30.6] | 120.4 / 123.9 | 0.24 | 20.0% |
| pi0.5 | 29/39 | 29/39 | 14/39 | 28/39 | 7 / 6 | -2.6 [-16.7, +9.5] | 103.3 / 112.2 | 0.30 | 28.0% |
| UniVLA | 14/39 | 1/39 | 0/39 | 1/39 | 14 / 1 | -33.3 [-52.8, -16.7] | 129.7 / 133.3 | 0.87 | 66.7% |
| GR00T-N1.7-LIBERO | 17/39 | 18/39 | 18/39 | 14/39 | 5 / 2 | -7.7 [-16.7, +0.0] | 104.4 / 169.4 | 0.23 | 20.7% |
| CogACT-Libero | 23/39 | 21/39 | 22/39 | 21/39 | 3 / 1 | -5.1 [-14.3, +5.6] | 147.6 / 150.5 | 0.30 | 20.7% |
| pi0-fast | 29/39 | 25/39 | 23/39 | 10/39 | 20 / 1 | -48.7 [-66.7, -33.3] | 514.5 / 4579.8 | 0.85 | 59.4% |
| SmolVLA | 10/39 | 12/39 | 14/39 | 14/39 | 1 / 5 | +10.3 [+4.8, +16.7] | 268.6 / 274.5 | 0.36 | 33.7% |
| INTACT-zero | 20/39 | 18/39 | 22/39 | 20/39 | 0 / 0 | +0.0 [+0.0, +0.0] | 8.9 / 11.8 | 0.02 | 0.0% |
| TBD-VLA | 26/39 | 26/39 | 22/39 | 20/39 | 11 / 5 | -15.4 [-26.2, -2.8] | 250.2 / 316.0 | 0.32 | 27.9% |
| MolmoAct2-LIBERO | 32/39 | 28/39 | 25/39 | 6/39 | 26 / 0 | -66.7 [-76.2, -55.6] | 706.8 / 735.1 | 0.62 | 59.1% |

Δ = Pace − Lockstep. Percentile intervals resample source tasks within each suite (10,000 draws; eight clusters, not 39 independent tasks). Lost/gained counts use matched IDs.

Latency pools synchronized replans in Lockstep and Pace. RTF = inference time / simulated duration on Pace. This is a physical-step budget simulation, not a real robot.

The first eight policies use the archived evaluation. Their render/compute co-location was not independently verified. The two historical JAX workers reported only `CUDA_GPU` at Gate 0.3; the RTX 4090 label is from the original run disclosure. Do not infer hardware-independent speedups.

TBD-VLA executes 12 of 16 steps per replan (16 declared). MolmoAct2-LIBERO executes 10 of 10. The separate tool-agent result is not a native policy or an eleventh Core model.
