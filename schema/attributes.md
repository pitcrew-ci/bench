# Attributes of the raw data

The harness writes one span for each run. The span name is
`pitcrew.bench.run`. The attributes start with `pitcrew.bench.`.

## Span attributes

| Name | Type | Description |
| --- | --- | --- |
| `pitcrew.bench.campaign` | string | The campaign name. |
| `pitcrew.bench.window` | int | The window number in the campaign. |
| `pitcrew.bench.suite` | string | The suite letter (`H`, `S`, `D`, `R`, `N`, `T`, `M`). |
| `pitcrew.bench.cell` | string | The cell ID. |
| `pitcrew.bench.variant` | string | The variant ID. The baseline is `off`. |
| `pitcrew.bench.job_index` | int | The job index in the window. |
| `pitcrew.bench.block` | int | The block number. |
| `pitcrew.bench.half` | int | The half of the block: 1, or 2 (the reverse order). |
| `pitcrew.bench.position` | int | The position in the half block. |
| `pitcrew.bench.warmup` | bool | `true` for a warm-up run. A warm-up run does not count. |
| `pitcrew.bench.status` | string | `ok`, `failed` or `expected_fail`. |
| `pitcrew.bench.exit_code` | int | The exit code of `run.sh`. |
| `pitcrew.bench.nosync_calls` | int | The sum of the calls in the nosync record files of the run. |
| `pitcrew.bench.data_fstype` | string | File system type of the `data` folder of the work folder after `up.sh` (`ext4`, `tmpfs`, `apfs`, `hfs`, ...), or `none`. |
| `pitcrew.bench.data_bytes` | int | The size of the data folder after the run, if the cell sets it. |
| `pitcrew.bench.metric.<name>` | double | A number of the run that is not a time, if the cell writes it to `metrics.txt` (one `name value` line for each number). Example: `pitcrew.bench.metric.tps` of `m-pg-garage`. |

## Resource attributes

| Name | Type | Description |
| --- | --- | --- |
| `service.name` | string | Always `pitcrew-bench`. |
| `service.version` | string | The version of the bench harness. |
| `pitcrew.bench.pit_version` | string | The `pit` version of `bench.lock.json`. |
| `pitcrew.bench.runner_label` | string | The runner label: `BENCH_RUNNER_LABEL` (suite M), else the label of `bench.lock.json`. |
| `pitcrew.bench.fsync_rate` | double | The raw fsync calls for each second at the start of the job. |

## Other files in one artifact

- `bench.otlp.jsonl`: the spans. One line is one `ExportTraceServiceRequest`.
- `pit.otlp.jsonl`: a copy of the `pit` results file.
- `job.json`: the cell, the campaign, the window, the job index, the
  seed, the order, the runner label, the image version, and the two
  fsync rates (`fsync_rate_start`, `fsync_rate_end`).

The schema URL is `https://opentelemetry.io/schemas/1.45.0`.
