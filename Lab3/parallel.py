import os
from concurrent.futures import ThreadPoolExecutor

WORKERS = max(1, os.cpu_count() or 1)
MIN_ROWS_PER_BAND = 64


def split_rows(n_rows, parts):
    parts = max(1, min(parts, n_rows))
    step, extra = divmod(n_rows, parts)
    bands, r = [], 0
    for i in range(parts):
        r1 = r + step + (1 if i < extra else 0)
        bands.append((r, r1))
        r = r1
    return bands


def run_bands(job, n_rows, workers=None):
    workers = workers or WORKERS
    parts = min(workers, max(1, n_rows // MIN_ROWS_PER_BAND))
    bands = split_rows(n_rows, parts)
    if len(bands) == 1:
        job(*bands[0])
        return
    with ThreadPoolExecutor(max_workers=len(bands)) as pool:
        futures = [pool.submit(job, r0, r1) for r0, r1 in bands]
        for f in futures:
            f.result()