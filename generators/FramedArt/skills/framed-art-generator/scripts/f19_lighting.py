"""Elements ready to print for inside lighting: each one hollowed (f17_hollow.py), its number cut into the floor ring
(f15_engrave.py) and its support built (f18_support.py). One element is a job; many are done on most of the cores, the shapes
crossing to the workers as BREP bytes.

An element that cannot be made comes back as ("out", reason): the funnel and the tube cluster are not hollowed (the cups are too
narrow for a skin), the others when their hollow or their support fails.
"""
import io
import os
from concurrent.futures import ProcessPoolExecutor

from f08_shapes import local, wire_of
from f15_engrave import engrave_ring
from f17_hollow import NotHollowed, hollow, mended
from f18_support import NoSupport, support

SHARE_OF_CORES = 0.8
TOGETHER = 3                      # this many or fewer are done one after the other
NOT_HOLLOWED_SHAPES = {"funnel": "the funnel top is not hollowed", "tube cluster": "the tube cluster top is not hollowed"}


def lit(shape, element, skin: float, bottom: float, border: float) -> tuple:
    """("ok", shell, support, info) or ("out", reason, None, None). info: how, border, skin (the thinnest wall), tips, trunks,
    farthest, support_mm3, engraving (why not, "" when done)."""
    try:
        done = hollow(shape.Solids()[0], wire_of(local(element.pieces)), skin, bottom, border)
        held = support(done)
    except (NotHollowed, NoSupport) as e:
        return "out", e.reason, None, None
    shell, why = engrave_ring(done.shell, element, wire_of(local(element.pieces)), done.hole, done.border)
    kept = mended(shell)                                            # the engraving must not turn it inside out in the file
    shell, why = (kept, why) if kept is not None else (done.shell, "the engraving was not kept")
    info = dict(how=done.how, border=done.border, skin=round(done.skin, 2), tips=held.tips, trunks=held.trunks,
                farthest=held.farthest, support_mm3=round(held.volume, 1), engraving=why)
    return "ok", shell, held.support, info


def _bytes(shape) -> bytes:
    data = io.BytesIO()
    shape.exportBrep(data)
    return data.getvalue()


def _lit_bytes(job) -> tuple:
    """In a worker: lit() on a shape passed as BREP bytes; shapes go back as BREP bytes."""
    import cadquery as cq

    data, element, *settings = job
    state, a, b, info = lit(cq.Shape.importBrep(io.BytesIO(data)), element, *settings)
    return (state, a, None, None) if state == "out" else (state, _bytes(a), _bytes(b), info)


def lit_all(shapes, elements, skin: float, bottom: float, border: float, skip: dict) -> list:
    """lit() of every element in order; skip: {index: reason} of the ones that are not tried."""
    import cadquery as cq

    todo = [i for i in range(len(elements)) if i not in skip]
    out = [("out", skip.get(i, ""), None, None) for i in range(len(elements))]
    workers = min(61, int(SHARE_OF_CORES * (os.cpu_count() or 1)))
    if len(todo) <= TOGETHER or workers < 2:
        for i in todo:
            out[i] = lit(shapes[i], elements[i], skin, bottom, border)
        return out
    jobs = [(_bytes(shapes[i]), elements[i], skin, bottom, border) for i in todo]
    with ProcessPoolExecutor(workers) as pool:
        for i, (state, a, b, info) in zip(todo, pool.map(_lit_bytes, jobs)):
            out[i] = (state, a, None, None) if state == "out" else (
                state, cq.Shape.importBrep(io.BytesIO(a)), cq.Shape.importBrep(io.BytesIO(b)), info)
    return out
