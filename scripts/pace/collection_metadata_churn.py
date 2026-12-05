"""Isolate document-metadata growth under repeated replacements and periodic graph compaction.

Can load a frozen older Python package over a compatible native extension for a paired check.
Container sizes are shallow Python allocation estimates, not process memory measurements.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

import numpy as np

import stream_controls as common


def run(output, *, source=None, cycles=8192, documents=8, compact_every=32):
    if cycles < 1 or documents < 2 or compact_every < 1:
        raise ValueError("positive cycles/compaction interval and at least two documents required")
    import epzero
    if source is not None:
        epzero.__path__.insert(0, str(Path(source).resolve()))
    from epzero import ir, _core
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    checkpoints = sorted({0, cycles} | {step for step in (64, 256, 1024, 4096) if step <= cycles})
    common.dump(output / "plan.json", {"cycles": cycles, "documents": documents,
        "compact_every": compact_every, "checkpoints": checkpoints, "runner_sha256": common.digest(__file__),
        "ir_sha256": common.digest(ir.__file__), "native_sha256": common.digest(_core.__file__),
        "source_package": str(Path(ir.__file__).parent), "epzero_version": epzero.__version__,
        "scope": "fixed live population and vocabulary; replaces all documents each cycle; load/save at checkpoints",
        "limits": ["shallow container estimates exclude keys/values and process overhead",
                   "constant vocabulary does not test text-index vocabulary growth", "not a performance benchmark"]})
    ids = [f"doc-{i}" for i in range(documents)]
    vectors = np.eye(documents, dtype=np.float32)
    texts = ["fixed vocabulary"] * documents
    collection = ir.Collection.build(ids, vectors, texts=texts, metric="l2", M=4, ef_construction=32, quantization="none")
    observations = []
    started = time.perf_counter()
    for cycle in range(cycles + 1):
        if cycle:
            vectors = np.eye(documents, dtype=np.float32) + cycle
            collection.add(ids, vectors, texts=texts)
            if cycle % compact_every == 0:
                collection.compact(threads=1)
        if cycle not in checkpoints:
            continue
        next_label = getattr(collection, "_next_label", len(collection._ids))
        if next_label != documents * (cycle + 1) or len(collection) != documents:
            raise ValueError("allocation history or live document count changed")
        for doc, vector in zip(ids, vectors):
            if not np.array_equal(collection.index.get_vector(collection._labels[doc]), vector):
                raise ValueError("replacement vector mismatch")
        found = collection.retrieve(["q"], texts=["fixed vocabulary"], mode="keyword", k=documents)["q"]
        if set(doc for doc, _ in found) != set(ids):
            raise ValueError("keyword documents changed")
        collection.save(output / "collection")
        manifest = json.loads((output / "collection/collection.json").read_text())
        metadata = output / "collection" / manifest["generation"] / "ids.json"
        row = {"cycle": cycle, "live": len(collection), "next_label": next_label,
               "metadata_version": manifest["version"], "stored_label_entries": len(collection._ids),
               "ids_container_bytes": sys.getsizeof(collection._ids),
               "reverse_map_bytes": sys.getsizeof(collection._labels), "metadata_file_bytes": metadata.stat().st_size,
               "native_bytes": collection.index.memory_bytes, "native_capacity": collection.index.capacity,
               "native_tombstones": collection.index.deleted_count}
        collection = ir.Collection.load(output / "collection")
        if collection._labels != {doc: documents * cycle + i for i, doc in enumerate(ids)}:
            raise ValueError("label mapping changed across restart")
        collection.prune_snapshots(output / "collection", keep=2, dry_run=False)
        observations.append(row)
        common.dump(output / "observations.json", observations)
        print(json.dumps(row), flush=True)
    result = {"status": "passed", "cycles": cycles, "elapsed_seconds": time.perf_counter() - started,
              "final": observations[-1], "plan_sha256": common.digest(output / "plan.json"),
              "observations_sha256": common.digest(output / "observations.json")}
    common.dump(output / "complete.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--cycles", type=int, default=8192)
    parser.add_argument("--documents", type=int, default=8)
    parser.add_argument("--compact-every", type=int, default=32)
    print(json.dumps(run(**vars(parser.parse_args())), indent=2))


if __name__ == "__main__":
    main()
