#!/home/ubuntu/repos/timestral-env/bin/python

import json
import os
import sys
from collections import defaultdict

import numpy as np
import torch
from timestral import TimestralForecaster


MAX_CONTEXT = 2048
BATCH_SIZE = 256
OUTPUT_LEVELS = (0.01, 0.05, 0.10, 0.50, 0.90, 0.95, 0.99)
FORECASTERS = {}

torch.set_num_threads(os.cpu_count() or 1)


def get_forecaster(model_suffix):
    if model_suffix not in FORECASTERS:
        FORECASTERS[model_suffix] = TimestralForecaster.from_pretrained(
            f"mistralai/{model_suffix}",
            device="cpu",
        )
    return FORECASTERS[model_suffix]


def forecast_rows(rows):
    outputs = [None] * len(rows)
    grouped_rows = defaultdict(list)

    for row_index, row in enumerate(rows):
        horizon = int(row["horizon"])
        if horizon == 0:
            outputs[row_index] = []
            continue
        model_suffix = str(row["model"])
        values = np.asarray(row["series"], dtype=np.float32)
        if values.size > MAX_CONTEXT:
            values = values[-MAX_CONTEXT:]
        grouped_rows[(model_suffix, horizon)].append((row_index, values))

    for (model_suffix, horizon), items in grouped_rows.items():
        context_length = max(1, max(values.size for _, values in items))
        context = np.full((len(items), 1, context_length), np.nan, dtype=np.float32)
        for batch_index, (_, values) in enumerate(items):
            if values.size:
                context[batch_index, 0, -values.size :] = values

        forecaster = get_forecaster(model_suffix)
        result = forecaster.forecast(context, prediction_length=horizon)
        quantiles = result.quantiles.detach().cpu().numpy()[:, 0]
        quantile_indices = [result.quantile_levels.index(level) for level in OUTPUT_LEVELS]
        selected = quantiles[:, :, quantile_indices]
        for batch_index, (row_index, _) in enumerate(items):
            outputs[row_index] = selected[batch_index].tolist()

    return outputs


def run():
    while True:
        header = sys.stdin.readline()
        if not header:
            return
        row_count = int(header.strip())

        remaining = row_count
        while remaining:
            batch_size = min(BATCH_SIZE, remaining)
            rows = []
            for _ in range(batch_size):
                line = sys.stdin.readline()
                if not line:
                    raise EOFError("ClickHouse closed stdin before the chunk was complete")
                rows.append(json.loads(line))

            for forecast in forecast_rows(rows):
                sys.stdout.write(
                    json.dumps({"result": forecast}, allow_nan=False, separators=(",", ":")) + "\n"
                )
            sys.stdout.flush()
            remaining -= batch_size


if __name__ == "__main__":
    run()
