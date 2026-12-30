"""Elements ready to print for inside lighting: each one hollowed (f17_hollow.py), and its support built (f18_support.py) with the
number of the element raised on the plate of the support. One element is a job; many are done on most of the cores, the shapes
crossing to the workers as BREP bytes.

OpenCascade can take a whole process down (an access violation, seen in the union of a support), so every worker is a pool of its
own: a crash is known to be of one element, which is done again without the support setting it died on.

An element that cannot be made comes back as ("out", reason): the funnel and the tube cluster are not hollowed (the cups are too
narrow for a skin), the others when their hollow or their support fails.
"""
import io
import os
import pickle
import tempfile
import threading
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from functools import partial
from pathlib import Path

from f08_shapes import local, wire_of
from f17_hollow import NotHollowed, hollow
from f18_support import NoSupport, support

SHARE_OF_CORES = 0.8
CRASHED = "OpenCascade crashed on it"
NOT_HOLLOWED_SHAPES = {"funnel": "the funnel top is not hollowed", "tube cluster": "the tube cluster top is not hollowed"}


def lit(shape, element, skin: float, bottom: float, border: float, banned=(), trying=None) -> tuple:
    """("ok", shell, support, info) or ("out", reason, None, None). info: how, border, skin (the thinnest wall), tips, trunks,
    farthest, support_mm3, engraving (why not, "" when done)."""
    try:
        done = hollow(shape.Solids()[0], wire_of(local(element.pieces)), skin, bottom, border)
        held = support(done, number=element.number, banned=banned, trying=trying)
    except (NotHollowed, NoSupport) as e:
        return "out", e.reason, None, None
    info = dict(how=done.how, border=done.border, skin=round(done.skin, 2), tips=held.tips, trunks=held.trunks,
                farthest=held.farthest, support_mm3=round(held.volume, 1), engraving=held.engraving)
    return "ok", done.shell, held.support, info


def _bytes(shape) -> bytes:
    data = io.BytesIO()
    shape.exportBrep(data)
    return data.getvalue()


def _lit_bytes(job, banned, trying) -> tuple:
    """In a worker: lit() on a shape passed as BREP bytes; shapes go back as BREP bytes."""
    import cadquery as cq

    data, element, *settings = job
    state, a, b, info = lit(cq.Shape.importBrep(io.BytesIO(data)), element, *settings, banned=banned, trying=trying)
    return (state, a, None, None) if state == "out" else (state, _bytes(a), _bytes(b), info)


def _note(path: str, attempt) -> None:
    Path(path).write_bytes(pickle.dumps(attempt))


def survive(job, jobs: list, workers: int, gave_up) -> list:
    """[job(args, banned, trying) for args in jobs], on `workers` processes. job calls trying(attempt) before each thing that
    may crash and skips the attempts in banned. A job that crashes is run again with its last attempt banned; one that crashes
    without a new attempt is given up: gave_up is its result."""
    if not jobs:
        return []
    own, pools = threading.local(), []

    def one(index, folder):
        note = Path(folder) / str(index)
        banned = set()
        while True:
            if getattr(own, "pool", None) is None:
                own.pool = ProcessPoolExecutor(1)
                pools.append(own.pool)
            try:
                return own.pool.submit(job, jobs[index], frozenset(banned), partial(_note, str(note))).result()
            except BrokenProcessPool:
                own.pool.shutdown()
                own.pool = None
                attempt = pickle.loads(note.read_bytes()) if note.exists() else None
                if attempt is None or attempt in banned:
                    return gave_up
                banned.add(attempt)

    with tempfile.TemporaryDirectory() as folder:
        try:
            with ThreadPoolExecutor(max(1, min(workers, len(jobs)))) as threads:
                return list(threads.map(one, range(len(jobs)), [folder] * len(jobs)))
        finally:
            for pool in pools:
                pool.shutdown()


def lit_all(shapes, elements, skin: float, bottom: float, border: float, skip: dict) -> list:
    """lit() of every element in order; skip: {index: reason} of the ones that are not tried."""
    import cadquery as cq

    todo = [i for i in range(len(elements)) if i not in skip]
    out = [("out", skip.get(i, ""), None, None) for i in range(len(elements))]
    workers = min(61, int(SHARE_OF_CORES * (os.cpu_count() or 1)))
    jobs = [(_bytes(shapes[i]), elements[i], skin, bottom, border) for i in todo]
    for i, (state, a, b, info) in zip(todo, survive(_lit_bytes, jobs, workers, ("out", CRASHED, None, None))):
        out[i] = (state, a, None, None) if state == "out" else (
            state, cq.Shape.importBrep(io.BytesIO(a)), cq.Shape.importBrep(io.BytesIO(b)), info)
    return out
