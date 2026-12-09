# Description encoder: validation results

| Model | Params (M) | Size (MB) | Train (s) | CPU latency mean / p95 (ms) | event_type acc / F1 | zone acc / F1 | severity acc / F1 | vague acc / F1 | All-4 exact | Mean F1 |
|---|---|---|---|---|---|---|---|---|---|---|
| minilm | 117.7 | 487.8 | 73.2 | 20.2 / 22.1 | 0.96 / 0.96 | 0.99 / 0.99 | 0.82 / 0.85 | 0.99 / 0.99 | 0.78 | 0.95 |
| xlmr | 278.1 | 1129.4 | 161.9 | 50.6 / 58.6 | 0.93 / 0.93 | 0.99 / 0.99 | 0.90 / 0.92 | 1.00 / 1.00 | 0.85 | 0.96 |
