import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from parsers import parse_file, ImageInfo


SUPPORTED = {".jpg", ".jpeg", ".gif", ".tif", ".tiff", ".bmp", ".png", ".pcx"}


def collect_files(folder, max_files=100000):
    result = []
    for root, _, files in os.walk(folder):
        for name in files:
            ext = os.path.splitext(name)[1].lower()
            if ext in SUPPORTED:
                result.append(os.path.join(root, name))
                if len(result) >= max_files:
                    return result
    return result


def scan_folder(folder, progress_cb=None, done_cb=None, workers=8, max_files=100000):
    files = collect_files(folder, max_files)
    total = len(files)
    results = []
    start = time.time()

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(parse_file, p): p for p in files}
        for i, fut in enumerate(as_completed(futures), 1):
            try:
                results.append(fut.result())
            except Exception as e:
                p = futures[fut]
                info = ImageInfo(filename=os.path.basename(p),
                                 status="Повреждён", error=str(e))
                results.append(info)
            if progress_cb:
                progress_cb(i, total, time.time() - start)

    results.sort(key=lambda x: x.filename.lower())
    if done_cb:
        done_cb(results, time.time() - start)
    return results