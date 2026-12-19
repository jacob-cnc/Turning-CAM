from dataclasses import replace
from math import hypot

import pytest

from turning import kernel as k
from turning.domain import FormType
from turning.examples import twin_start
from turning.geometry import stock_face
from turning.planner import generate
from turning.post import draft, verify
from turning.stock import Rejected, Sync
from turning.threading import contour, depths


def test_twin():
    j = twin_start()
    op = j.operations[0]
    j = replace(j, operations=(replace(op, thread=replace(op.thread, entry=7)),))
    r = generate(j)
    assert k.symmetric_area(r.stock.shape, stock_face(j.stock)) < 1e-7
    passes = [rec.command for rec in r.stock.history if rec.command.label == "thread"]
    assert len(passes) == 14
    for i, c in enumerate(passes):
        assert c.path.a.real == 7 and c.path.b.real == -25.4
        assert (c.sync.phase + 360 * 7 / c.sync.lead) % 360 == pytest.approx(180 * (i // 7))
    listing = draft(r)
    assert listing.text.count("(SYNC ") == 28
    with pytest.raises(ValueError):
        verify(r, replace(listing, text=listing.text.replace("K0.125", "K0.126")))


@pytest.mark.parametrize("form", list(FormType))
def test_forms(form):
    t = replace(
        twin_start().operations[0].thread,
        form=form,
        taper=1 / 16 if form == FormType.NPT else 0,
        angle={FormType.ACME: 29, FormType.TRAPEZOID: 30}.get(form, 60),
    )
    edges = contour(t, False)
    assert abs(edges[-1].b.imag - (10 + t.taper * 12.7)) < 1e-7
    assert depths(t, 1)[-2:] == (0.9, 0.9)
    assert depths(replace(t, equal_depth=True))[0] == pytest.approx(0.15)
    with pytest.raises(Rejected):
        contour(replace(t, pitch_diameter=t.diameter + 1), False)
    assert Sync(2, 0, False).distance(k.Curve(0, -1 + 1j / 32)) == pytest.approx(
        2 * hypot(1, 1 / 32)
    )
