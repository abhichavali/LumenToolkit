"""3D: run with `python tests/test_space.py` (or pytest). Draws small frames and looks at pixels."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np

from ltk import *  # noqa: F401,F403
from ltk import render, space
from ltk.scene import Scene

W = 480


def build(f):
    s = Scene(f.__name__)
    out = f(s)
    s.finish()
    s.duration = max(s.duration, 0.1)
    return s, out


def px(im, p):
    """Mean color around a frame point."""
    x, y = int((p[0] / FRAME_WIDTH + 0.5) * W), int((0.5 - p[1] / 8) * W * 9 / 16)
    return im[y - 1:y + 2, x - 1:x + 2].reshape(-1, 3).mean(0)


def lit(im, over=40): return float((im.max(-1) > over).mean())


def faint():
    """Apple's software renderer, on Macs without a graphics card such as GitHub's, gives half of dFdx, so a mesh's lines come out half as bright."""
    return 0.5 if "Apple Software" in render.gl().ctx.info["GL_RENDERER"] else 1


def test_projection_matches_2d_from_above():
    sp = Space(theta=0, phi=0, persp=0.7)
    assert np.allclose(sp.project((1.5, -2, 0)), (1.5, -2, 0))
    assert np.allclose(Space(theta=0, phi=90 * DEG, persp=0).project((1, 5, 2)), (1, 2, 0))


def test_occlusion():
    def f(s):
        sp = Space(theta=0, phi=90 * DEG, persp=0)
        sp.sphere(1, color=BLUE, mesh=False)
        sp.line((-3, 2, 0), (3, 2, 0), color=RED, stroke_width=20)      # behind
        sp.line((-3, -2, .5), (3, -2, .5), color=RED, stroke_width=20)  # in front
        s.add(sp)
        s.wait(1)
    im = render.frame(build(f)[0], 0.5, W)
    assert px(im, (0, 0))[2] > px(im, (0, 0))[0], "sphere hides the line behind it"
    assert px(im, (0, .5))[0] > 200 and px(im, (0, .5))[2] < 120, "line in front is drawn over the sphere"
    assert px(im, (2, 0))[0] > 200


def test_glass_shows_what_is_behind():
    def f(s):
        sp = Space(theta=0, phi=90 * DEG, persp=0)
        sp.surface(lambda u, v: (u, 0 * u, v), (-1, 1), (-1, 1), color=BLUE, opacity=.5, mesh=False)
        sp.line((-3, 2, 0), (3, 2, 0), color=RED, stroke_width=30)
        sp.line((-3, 2, .5), (3, 2, .5), color=RED, stroke_width=30, opacity=.6)
        sp.line((-3, -2, -.5), (3, -2, -.5), color=RED, stroke_width=30, opacity=.6)
        s.add(sp)
        s.wait(1)
    im = render.frame(build(f)[0], 0.5, W)
    clear, behind, front = px(im, (2, 0)), px(im, (0, 0)), px(im, (0, -.5))
    assert clear[0] > behind[0] > 60 and behind[2] > clear[2]
    assert front[0] > px(im, (0, .5))[0], "a translucent line in front is less tinted than one behind"


def test_crossing_glass():
    def f(s, both=True):
        sp = Space(theta=0, phi=0)
        sp.polygon((-3, -2, 0), (3, -2, 0), (3, 2, 0), (-3, 2, 0), color=WHITE, opacity=.3, shade=0, edges=False)
        if both:     # leans through the first: above it on the right, below it on the left
            sp.surface(lambda u, v: (u, v, u), (-2, 2), (-1, 1), color=RED, opacity=.5, mesh=False, shade=0)
        s.add(sp)
        s.wait(1)
    one = render.frame(build(lambda s: f(s, False))[0], 0.5, W)
    assert abs(px(one, (0, 0))[0] - 0.3 * 255) < 3, "blended once"
    im = render.frame(build(f)[0], 0.5, W)
    left, right = px(im, (-1, 0)), px(im, (1, 0))
    g = 98 / 255
    assert abs(left[1] / 255 - (.3 + .7 * .5 * g)) < .02 and abs(right[1] / 255 - (.5 * g + .5 * .3)) < .02, (left, right)


def test_things_appear_when_introduced():
    def f(s):
        sp = Space()
        ax = sp.axes()
        s.play(FadeIn(ax))
        g = sp.graph(lambda x, y: 0 * x + 1)
        s.play(ShowCreation(g))
        h = sp.graph(lambda x, y: x * y, color=RED)
        s.play(Transform(g, h))
        s.play(FadeOut(g))
        s.wait(1)
        return sp, g, h
    s, (sp, g, h) = build(f)
    a, b, c, d, e = (lit(render.frame(s, t, W)) for t in (0.99, 1.5, 1.99, 2.99, 4.5))
    assert a < 0.03 < b < c and d > 0.05 and abs(e - a) < 0.003, (a, b, c, d, e)
    im = render.frame(s, 2.98, W)
    assert im[..., 0].sum() > im[..., 2].sum(), "now red"


def test_whole_space_comes_with_its_contents():
    def f(s):
        sp = Space()
        sp.cube(2)
        s.play(FadeIn(sp))
        s.wait(1)
        s.play(FadeOut(sp))
        s.wait(1)
    s, _ = build(f)
    assert lit(render.frame(s, 1.5, W)) > 0.03 and lit(render.frame(s, 3.5, W)) == 0


def test_what_left_with_the_space_stays_gone():
    def f(s):
        sp = Space()
        c = sp.cube(2)
        s.play(FadeIn(c))
        s.clear(run_time=1)
        s.play(FadeIn(sp.dot((0, 0, 3))))
        s.wait(1)
    s, _ = build(f)
    assert lit(render.frame(s, 0.99, W)) > 0.03 and 0 < lit(render.frame(s, 3.5, W)) < 0.002


def test_functions_follow_trackers_and_nothing_redraws_when_still():
    def f(s):
        sp, t = Space(theta=0, phi=90 * DEG, persp=0), ValueTracker(-1.0)
        d = sp.dot(lambda: (t(), 0, 1), color=YELLOW, radius=.2)
        s.add(sp, Dot((5, 0, 0)))
        s.play(t.to(1), run_time=1)
        s.wait(2)
        return sp, d
    s, (sp, d) = build(f)
    assert px(render.frame(s, 0, W), (-1, 1))[0] > 200
    assert px(render.frame(s, 1.5, W), (1, 1))[0] > 200
    CLOCK.t = 0.5
    assert sp.until(0.5) == 0.5
    CLOCK.t = 1.5
    assert sp.until(1.5) == INF
    CLOCK.t = None
    n, draw = [], space._GPU.draw
    space._GPU.draw = lambda *a, **k: n.append(1) or draw(*a, **k)
    try:
        for t in (1.6, 1.7, 1.8):
            render.frame(s, t, W)
    finally:
        space._GPU.draw = draw
    assert not n


def test_morph_is_a_blend():
    def f(s):
        sp = Space()
        g = sp.graph(lambda x, y: 0 * x)
        s.add(sp)
        s.play(g.animate.become_surface(lambda x, y: 0 * x + 2), rate_func=linear)
        return g
    _, g = build(f)
    CLOCK.t = 0.25
    try:
        assert np.allclose(g.get("geom").arr()[..., 2], 0.5)
    finally:
        CLOCK.t = None


def test_moving_in_3d():
    sp = Space()
    c = sp.cube(1, (1, 0, 0))
    c.shift((0, 0, 2)).rotate(90 * DEG, axis=OUT, about_point=(0, 0, 0))
    assert np.allclose(c.center3(), (0, 1, 2), atol=1e-6)
    c.scale(2).move_to((3, 3, 3))
    assert np.allclose(np.ptp(c.corners(), axis=0), (2, 2, 2), atol=1e-6) and np.allclose(c.center3(), 3)
    g = sp.group(sp.dot((1, 0, 0)), sp.dot((-1, 0, 0))).rotate(90 * DEG)
    assert np.allclose(g[0].center3(), (0, 1, 0), atol=1e-6)


def test_flat_matches_the_2d_picture():
    def two(s):
        s.add(NumberPlane((-4, 4), (-3, 3)), Tex("x^2").move_to((1, 1, 0)))
        s.wait(1)

    def three(s):
        p, t = NumberPlane((-4, 4), (-3, 3)), Tex("x^2").move_to((1, 1, 0))
        s.add(p, t)
        s.wait(1)
        sp = Space(theta=0, phi=0)
        sp.flat(p, t)
        s.wait(1)
        s.play(sp.animate.orient(phi=60 * DEG))
        s.wait(1)
    a, (b, _) = render.frame(build(two)[0], 0.5, W), build(three)
    assert np.abs(a.astype(int) - render.frame(b, 0.5, W)).max() == 0
    assert np.abs(a.astype(int) - render.frame(b, 1.5, W)).mean() < 0.5
    assert np.abs(a.astype(int) - render.frame(b, 3.5, W)).mean() > 2


def test_holes_poles_and_plain_python_functions():
    import math
    sp = Space()
    g = sp.graph(lambda x, y: np.sqrt(1 - x * x - y * y), (-1, 1), (-1, 1))
    assert len(g.built().q) < 79 * 79 and np.isfinite(g.built().v).all()
    p = sp.graph(lambda x, y: abs(1 / (x + 1j * y)), n=81, z_clip=(0, 3))
    assert np.isfinite(p.built().v).all()
    assert sp.graph(lambda x, y: math.sin(x) * y, n=10).built().v.shape == (100, 11)
    for bad in (lambda: sp.surface(lambda x, y: x * y), lambda: sp.graph(lambda x, y: (x, y, x)), lambda: sp.sphere(1, colour=RED)):
        try:
            bad()
        except (ValueError, TypeError):
            continue
        raise AssertionError("should have been refused")


def test_things_in_one_plane_do_not_stripe():
    def shot(floor, z):
        def f(s):
            sp = Space(theta=0.5, phi=1.1)
            disc = lambda x, c, o: sp.surface(lambda r, a: (x + r * np.cos(a), r * np.sin(a), 0 * r + z), (0, 1), (0, TAU), n=(6, 60), color=c,
                                              opacity=o, mesh=False, shade=0)
            s.add(*([sp.plane((-6, 6), (-5, 5), opacity=0.4, mesh=False)] if floor else []), disc(-3, YELLOW, 0.8), disc(0, RED, 1))
            return sp
        s, sp = build(f)
        im = render.frame(s, 0.05, width=W).astype(int)
        k = W / (128 / 9)
        return [np.array([im[int((4 - q[1]) * k), int((q[0] + 64 / 9) * k)] for q in sp.project(np.array([[x + a, b, z] for a in (-.4, 0, .4) for b in (-.4, 0, .4)]))])
                for x in (-3, 0)]
    solid = shot(False, 0)[1]
    for z in (0, 0.004, 0.02):
        glass, red = shot(True, z)
        assert np.ptp(glass, axis=0).max() <= 3, (z, glass)
        assert abs(red - solid).max() <= 3, (z, red)


def at(t, f):
    """f() with the clock at t."""
    CLOCK.t = t
    try:
        return f()
    finally:
        CLOCK.t = None


# ---------- slices, contours, shadows
def test_slices_are_exact():
    sp, x = Space(), ValueTracker(0.0)
    ball = sp.sphere(1.5, n=(160, 120))
    c = sp.slice(ball, normal=(1, 1, 0), at=x)
    for d in (0.0, 0.9, -1.2):
        x.set_value(d)
        assert abs(c.area() - PI * (2.25 - d * d)) < 0.01, (d, c.area())
    x.set_value(3)
    assert c.area() == 0 and len(c.fill.built().q) == 1, "misses it"
    ring = sp.slice(sp.torus(2, .5, n=(200, 100)), normal=OUT)
    assert abs(ring.area() - PI * (2.5 ** 2 - 1.5 ** 2)) < 0.02, "a hole stays a hole"
    cube = sp.cube(2)
    hexa = sp.slice(cube, normal=(1, 1, 1))
    assert abs(hexa.area() - 3 * 3 ** 0.5) < 1e-5
    hill = sp.graph(lambda x, y: 1 - x * x, (-1, 1), (-1, 1), n=200)
    assert sp.slice(hill, normal=UP).fill is None and abs(sp.slice(hill, normal=UP, base=0).area() - 4 / 3) < 1e-3
    cube.shift((5, 0, 0))
    assert hexa.area() == 0, "it follows the solid"


def test_contours_lie_on_their_level():
    sp, d = Space(), ValueTracker(0.0)
    g = sp.graph(lambda x, y: x * x + y * y, (-2, 2), (-2, 2), n=120)
    c = sp.contours(g, [1.0, 2.25], drop=d)
    v = c.built().v
    P = v[v[:, 3] >= 0]
    assert np.abs(np.hypot(P[:, 0], P[:, 1])[:, None] - (1, 1.5)).min(1).max() < 2e-3
    assert set(np.round(P[:, 2], 2)) == {1.0, 2.25}
    d.set_value(1.0)
    v = c.built().v
    assert np.ptp(v[v[:, 3] >= 0][:, 2]) < 1e-6, "all on the floor"


def test_shadow_from_a_lamp_on_the_pole_is_the_stereographic_projection():
    sp = Space()
    th = 1.1
    c = sp.curve(lambda t: (np.sin(th) * np.cos(t), np.sin(th) * np.sin(t), 1 - np.cos(th)), (0, TAU))
    v = sp.shadow(c, light=(0, 0, 2)).built().v
    P = v[v[:, 3] >= 0]
    assert np.allclose(np.hypot(P[:, 0], P[:, 1]), 2 * np.tan(th / 2), atol=1e-3) and np.abs(P[:, 2]).max() < 0.01
    b = sp.cube(1, (0, 0, 2))
    s = sp.shadow(b)
    b.shift((3, 0, 0))
    assert np.allclose(s.center3()[:2], (3, 0)) and np.allclose(np.ptp(s.corners(), axis=0), (1, 1, 0), atol=1e-6)


def test_cutting_open():
    def f(s):
        sp = Space(theta=0, phi=90 * DEG, persp=0)
        b = sp.sphere(1.5, color=BLUE, mesh=False)
        sp.ball((0, 0, 0), .5, color=RED)
        s.add(sp)
        s.wait(1)
        s.play(b.animate.cut(DOWN, 0.0), rate_func=linear)
        s.wait(1)
        s.play(b.animate.uncut())
        s.wait(1)
        return b
    s, b = build(f)
    a, c, e = (px(render.frame(s, t, W), (0, 0)) for t in (0.5, 2.5, 4.5))
    assert a[2] > a[0] and c[0] > 2 * c[2] and np.allclose(a, e, atol=2), (a, c, e)
    assert at(1.5, b.plane)[3] < 0.85 and at(4.5, lambda: b.get("cut")) is None


# ---------- making solids
def test_solids_have_the_right_shape():
    sp = Space()
    r = sp.revolve(lambda x: np.sqrt(np.clip(1 - x * x, 0, 1)), (-1, 1), n=(120, 200))
    assert np.allclose(np.linalg.norm(r.built().v[:, :3], axis=1).max(), 1, atol=1e-3)
    can = sp.revolve(lambda x: 0 * x + 1, (0, 2))
    assert abs(sp.slice(can, normal=RIGHT, at=1).area() - PI) < 0.01 and abs(sp.slice(can, normal=UP, at=0.0).area() - 4) < 0.02
    N = can.built().v[:, 3:6]
    assert (np.abs(N).max(1) > 0.99 - 0.3 * (np.abs(N[:, 0]) < 0.5)).all(), "flat ends, sharp rims"
    t = sp.tube(lambda t: (2 * np.cos(t), 2 * np.sin(t), 0 * t), (0, TAU), r=.3)
    P = t.built().v[:, :3]
    assert np.allclose(np.hypot(np.hypot(P[:, 0], P[:, 1]) - 2, P[:, 2]), .3, atol=1e-3)
    for name, n in dict(tetrahedron=4, cube=6, octahedron=8, dodecahedron=12, icosahedron=20).items():
        V = platonic(name)
        F = hull(V)
        assert len(F) == n and len(V) - sum(map(len, F)) // 2 + n == 2, name


def test_nets_fold():
    sp, k = Space(), ValueTracker(1.0)
    solid = sp.net("dodecahedron", fold=k)[0]
    P = solid.built().v[:, :3]
    assert abs(P[:, 2].min()) < 1e-6 and len(np.unique(np.round(P[::1], 4), axis=0)) >= 20
    assert np.allclose(np.linalg.norm(platonic("dodecahedron"), axis=1), 1)
    k.set_value(0.0)
    assert np.abs(solid.built().v[:, 2]).max() < 1e-6, "flat"
    k.set_value(0.5)
    assert solid.built().v[:, 2].min() > -1e-6, "folds upward"


def test_crowds_and_columns():
    sp, n = Space(), ValueTracker(4)
    c = sp.columns(lambda x, y: x + y + 4, (0, 2), (0, 2), n=lambda: n())
    R = c.get("geom").arr()
    assert len(R) == 16 and abs((R[:, 3] * R[:, 4] * R[:, 5]).sum() - 24) < 1e-9
    n.set_value(10)
    assert len(c.get("geom").arr()) == 100

    def f(s):
        sp = Space(theta=0, phi=0, persp=0)
        sp.balls(np.array([(-2, 0, 0), (2, 0, 0)]), .5, colors=[RED, BLUE])
        sp.balls(np.array([(2, 0, 1)]), .2, color=GREEN)
        s.add(sp)
        s.wait(1)
    im = render.frame(build(f)[0], 0.5, W)
    assert px(im, (-2, 0))[0] > 150 and px(im, (2, 0))[1] > px(im, (2, 0))[2] and px(im, (2.35, 0))[2] > px(im, (2.35, 0))[0]
    assert lattice((2, 3, 4)).shape == (24, 3) and np.allclose(lattice(3).mean(0), 0)


def test_points_slopes_and_tangent_planes_follow_a_morph():
    def f(s):
        sp = Space()
        g = sp.graph(lambda x, y: x * y)
        s.add(sp)
        s.play(g.animate.become_surface(lambda x, y: x * y + 2 * x), rate_func=linear)
        return sp, g
    s, (sp, g) = build(f)
    assert np.allclose(g.at(1, 2), (1, 2, 4)) and np.allclose(g.slope(1, 2), (4, 1), atol=1e-4)
    assert np.allclose(at(0.5, lambda: g.at(1, 2)), (1, 2, 3)) and g.at(np.zeros(5), np.ones(5)).shape == (5, 3)
    assert np.allclose(np.cross(g.normal(1, 2), unit3((-4, -1, 1))), 0, atol=1e-4)
    t = g.tangent_plane(1, 2)
    v = t.built().v[:, :3] - (1, 2, 4)
    assert np.abs(v @ unit3((-4, -1, 1))).max() < 0.01


def unit3(v): return np.array(v) / np.linalg.norm(v)


def test_rise_starts_flat():
    def f(s):
        sp = Space()
        g, c = sp.graph(lambda x, y: 0 * x + 2), sp.columns(lambda x, y: 0 * x + 2, n=3)
        s.play(Rise(g), Rise(c), run_time=2, rate_func=linear)
        return g, c
    s, (g, c) = build(f)
    assert np.allclose(at(1.0, lambda: (g.corners()[:, 2].max(), c.corners()[:, 2].max())), 1)
    assert lit(render.frame(s, 1.0, W)) > .05


# ---------- fields
def test_streams_follow_the_field():
    sp = Space()
    F = lambda x, y, z: (-y, x, 0 * z)
    c = sp.stream(F, [(1, 0, 0), (2, 0, 0)], time=TAU)
    v = c.built().v
    P = v[v[:, 3] >= 0]
    assert np.abs(np.hypot(P[:, 0], P[:, 1])[:, None] - (1, 2)).min(1).max() < 1e-3
    a = sp.field(F, step=1.0)
    v = a.built().v
    P = v[(v[:, 3] >= 0) & (v[:, 4] == 1)][::2]
    assert len(P) == 24 * 5, "no arrow where the field is zero"
    fl = sp.stream(F, [(1, 0, 0)], flow=.5)
    fl.built()
    assert at(0.0, lambda: (fl.built(), fl.until(0.0))[1]) == 0.0, "pulses move forever"


# ---------- 2D things in space
def test_panels_and_wrapped_drawings():
    def f(s):
        sp = Space(theta=90 * DEG, phi=90 * DEG, persp=0)       # looking along x: y is across, z is up
        sq = Square(2, color=RED, fill_opacity=1)
        sp.panel(sq, at=(0, 0, 1), normal=RIGHT)
        s.add(sp)
        s.wait(1)
        s.play(sq.animate.shift(2 * RIGHT))
        s.wait(1)
        s.play(FadeOut(sq))
        s.wait(1)
    s, _ = build(f)
    a, b, c = (render.frame(s, t, W) for t in (0.5, 2.5, 4.5))
    assert px(a, (0, 1))[0] > 200 and px(a, (2, 1))[0] < 10 and px(a, (0, 3))[0] < 10
    assert px(b, (2, 1))[0] > 200 and px(b, (-.5, 1))[0] < 10 and lit(c) == 0

    def g(s):
        sp = Space(theta=0, phi=90 * DEG, persp=0)
        can = sp.cylinder(1, 2, color=BLUE, mesh=False)
        sp.wrap(can, Rectangle(PI / 2, 1, color=YELLOW, fill_opacity=1).move_to((-PI / 2 + TAU, .5, 0)))
        s.add(sp)
        s.wait(1)
    im = render.frame(build(g)[0], 0.5, W)
    (front, side) = px(im, (0, 0)), px(im, (-.9, 0))
    assert front[0] > 150 > 40 > front[2] and side[2] > 150 > 100 > side[0], (front, side)


def test_a_slice_lifts_off_without_a_jump():
    def f(s):
        sp = Space()
        c = sp.slice(sp.torus(1.5, .5, opacity=.3), normal=(0, 1, 0))
        s.add(sp)
        p = sp.lift(c, to=(4, 2), scale=1.5)
        s.play(p.go(run_time=1))
        s.wait(1)
        return sp, c, p
    s, (sp, c, p) = build(f)
    v = c.outline.built().v
    q = sp.project(v[v[:, 3] >= 0][:, :3].astype(float))
    b = at(0.0, lambda: p._bbox1())
    assert np.allclose((b[0], b[1]), q.min(0)[:2], atol=.03) and np.allclose((b[2], b[3]), q.max(0)[:2], atol=.03)
    b = at(1.5, lambda: p._bbox1())
    assert np.allclose(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), (4, 2), atol=.02) and abs(b[2] - b[0] - 1.5 * 4) < .08 and abs(b[3] - b[1] - 1.5) < .08


# ---------- camera and labels
def test_camera_moves():
    def f(s):
        sp, x = Space(), ValueTracker(0.0)
        s.add(sp)
        s.play(sp.tour(dict(theta=1.0, phi=.5), (.8, dict(zoom=2, center=(1, 0, 0))), dict(theta=0, phi=0, zoom=1)), run_time=4)
        sp.follow(lambda: (x(), 0, 0), ramp=.5)
        s.play(x.to(3), run_time=2)
        sp.follow(None)
        s.wait(2)
        s.play(sp.animate.face(RIGHT, at=(0, 0, 0)))
        return sp
    s, sp = build(f)
    c = lambda t: at(t, sp.camera)[0]
    T = np.linspace(0, 3.99, 400)
    th = np.array([at(t, lambda: sp.get("theta")) for t in T])
    assert abs(np.diff(th)).max() < .03 and th.max() <= 1 + 1e-9 and np.allclose(c(4)[:3, :3], np.eye(3), atol=1e-6)
    assert np.allclose(at(6.0, lambda: sp.project((3, 0, 0))), 0, atol=1e-6), "followed"
    assert np.allclose(at(7.5, lambda: sp.project((1, 0, 0))), 0, atol=1e-6), "and let go"
    assert np.allclose(at(9.0, lambda: sp.project((5, 1, 2))), (1, 2, 0), atol=1e-6), "a true 2D view from the side"


def test_labels_hide_behind_surfaces():
    def f(s):
        sp = Space(theta=0, phi=90 * DEG, persp=0)
        sp.sphere(1.5, color=BLUE, mesh=False)
        sp.label(Square(.8, color=RED, fill_opacity=1), (0, 3, 0), direction=ORIGIN, hide=True)
        sp.label(Square(.4, color=RED, fill_opacity=1), (0, -3, 1), direction=ORIGIN, hide=True)
        s.add(sp)
        s.wait(1)
    im = render.frame(build(f)[0], 0.5, W)
    assert px(im, (0, 0))[0] < 120 and px(im, (0, 1))[0] > 200


# ---------- the lint, and things that used to go wrong
def test_lint_sees_into_space():
    from ltk.check import lint_scene

    def f(s):
        sp = Space(phi=60 * DEG, theta=0)
        sp.cube(2).shift((0, 0, 1))
        s.add(sp)
        sp.sphere(1)                                   # never brought in
        g = sp.graph(lambda x, y: x * 0)
        s.play(FadeIn(g))
        s.play(Transform(g, sp.graph(lambda x, y: x)))      # a target: fine
        big = sp.cube(3, (6.8, 0, 0))
        s.play(FadeIn(big), FadeIn(sp.label("x^2 + y^2", (-7, 0, 0))), FadeIn(sp.label("a+b", (0, 0, 3), font_size=12)))
        s.wait(1)
    said = " / ".join(m for _, m in lint_scene(build(f)[0]))
    assert "1 3D thing(s) were made but never shown (a surface)" in said, said
    assert "a 3D surface runs off the frame" in said and "Tex('x^2 + y^2') is cut off at the left" in said and "tiny" in said, said


def test_what_came_with_the_space_is_there_before_it_moves():
    def f(s):
        sp = Space()
        c = sp.cube(2)
        s.add(sp)
        s.wait(1)
        s.play(c.animate.shift((0, 0, 1)))
    s, _ = build(f)
    assert lit(render.frame(s, 0.5, W)) > 0.03


def test_grid_without_a_sheet():
    def shot(o):
        def f(s):
            sp = Space(theta=0, phi=0)
            sp.plane((-3, 3), (-3, 3), opacity=o, color=WHITE)
            s.add(sp)
            s.wait(1)
        return render.frame(build(f)[0], 0.5, W)
    im = shot(0)
    assert px(im, (0.5, 0.5))[0] < 3 and lit(im, 40 * faint()) > 0.01 and px(shot(.25), (0.5, 0.5))[0] > 40


def test_loop_variables_survive_a_helper():
    sp = Space()

    def spot(where): return sp.dot(lambda: where())
    ds = [spot(lambda: (k, 0, 0)) for k in range(3)]
    assert [round(float(d.center3()[0])) for d in ds] == [0, 1, 2]


def test_graphics_memory_does_not_pile_up():
    """The same small target for every picture, and no buffers left behind by geometry that changes every frame."""
    def f(s):
        sp, x = Space(), ValueTracker(0.0)
        sp.curve(lambda t: (t, np.sin(t + x()), 0 * t), (-3, 3))
        sp.graph(lambda a, b: np.sin(a + x()) * b * .3, opacity=.5, n=30)
        s.add(sp)
        s.play(x.to(5), run_time=2)
    s, _ = build(f)
    for t in np.linspace(0, 1.9, 40):
        render.frame(s, float(t), W)
    G = space._gpu()
    n = lambda kind: sum(k[0] == kind for k in G.geo)
    assert n("line") <= 3 and n("surf") <= 3 and G.size[1] <= space.BAND and len(G.outs) <= 3
    held = {id(b[2][0]) for b in G.geo.values()}
    for t in np.linspace(0, 1.9, 40):
        render.frame(s, float(t), W)
    assert {id(b[2][0]) for b in G.geo.values()} == held, "buffers are taken over, not remade"



def test_points_on_a_surface_while_it_rises():
    def f(s):
        sp = Space()
        hill = sp.graph(lambda x, y: 1 + 0 * x, (-1, 1), (-1, 1))
        s.play(Rise(hill, rate_func=linear, run_time=2), FadeIn(hill.tangent_plane(0.2, 0.3)))
        return hill
    s, hill = build(f)
    z = [at(t, lambda: hill.at(0.2, 0.3)[2]) for t in (0, 1, 2)]
    assert np.allclose(z, [0, 0.5, 1], atol=0.02), z
    render.frame(s, 1.0, 320)


def test_tour_fills_in_missing_times():
    def f(s):
        sp = Space(theta=0, zoom=1)
        s.add(sp)
        s.play(sp.tour(dict(theta=1.0), (0.4, dict(theta=2.0)), dict(theta=3.0), run_time=10))
        return sp
    s, sp = build(f)
    got = [at(t, lambda: sp.get("theta")) for t in (0, 2, 4, 10)]
    assert np.allclose(got, [0, 1, 2, 3], atol=1e-6), got


def test_colors_for_many_things():
    sp = Space()
    b = sp.balls(lattice(3, 1), 0.1, colors=[RED, BLUE])
    c = b.built().v[:, 3:6]
    assert len(c) == 27 and np.allclose(c[0], c[2]) and not np.allclose(c[0], c[1])
    assert len(sp.balls(lattice(2, 1), 0.1, colors=[0.1 * i for i in range(8)]).built().v) == 8
    sp.cubes(lattice(2, 1), 0.2, colors=[RED]).built()
    try:
        sp.balls(lattice(2, 1), 0.1, colors=np.zeros((3, 3)))
    except ValueError as e:
        assert "3 entries for 8" in str(e)
    else:
        raise AssertionError("a wrong number of colors passed")


ROW = [RED, GREEN, BLUE, YELLOW, PURPLE, ORANGE]


def row_ball(s, i):
    sp = Space(zoom=0.5).shift((-6 + 2.4 * i, 0, 0))
    s.add(sp.sphere(1, color=ROW[i], mesh=False), sp)
    return sp


def test_many_spaces_at_once():
    def alone(i): return px(render.frame(build(lambda s: [row_ball(s, i), s.wait(1)])[0], 0.5, W), (-6 + 2.4 * i, 0))

    def f(s):
        sps, x = [row_ball(s, i) for i in range(6)], ValueTracker(0.0)
        s.add(Dot(radius=0.05).add_updater(lambda d: d.move_to((x(), 3, 0))))
        s.play(x.to(4), run_time=1)
        s.remove(*sps[:5])
        s.wait(1)
    want, s = [alone(i) for i in range(6)], build(f)[0]
    n, draw, G = [], space._GPU.draw, space._gpu()
    space._GPU.draw = lambda *a, **k: n.append(1) or draw(*a, **k)
    try:
        for t in (0.2, 0.4, 0.6):      # only the dot moves: each Space is drawn once
            im = render.frame(s, t, W)
            for i, c in enumerate(want):
                assert np.allclose(px(im, (-6 + 2.4 * i, 0)), c, atol=2), (t, i, px(im, (-6 + 2.4 * i, 0)), c)
    finally:
        space._GPU.draw = draw
    assert len(n) == 6 and len(G.outs) <= 7, (len(n), len(G.outs))      # these, and what the frame before showed

    def g(s):
        sp, x = Space(), ValueTracker(0.0)
        s.add(sp.dot(lambda: (x(), 0, 0), color=RED), sp)
        s.play(x.to(1), run_time=1)
    s, _ = build(g)
    for t in (0.2, 0.4, 0.6):
        render.frame(s, t, W)
    assert len(G.outs) <= 3, len(G.outs)      # what has left the screen is let go


def test_a_still_space_stays_while_others_come_and_go():
    def f(s):
        row_ball(s, 0)
        for i in range(1, 6):
            sp = row_ball(s, i)
            s.wait(0.5)
            s.remove(sp)
    s, _ = build(f)
    for i in range(24):
        assert px(render.frame(s, 0.05 + 0.1 * i, W), (-6, 0))[0] > 150, i


def test_a_magnifier_leaves_the_space_alone():
    def f(s, glass):
        sp = Space().shift((-4, 0, 0))
        s.add(sp.sphere(1, color=RED, mesh=False), sp)
        if glass:
            s.add(Magnifier((-4, 0, 0), to=(4, 0, 0), power=2.5, radius=1.5, color=BLACK))
        s.wait(1)
    a, b = (render.frame(build(lambda s: f(s, k))[0], 0.5, W) for k in (False, True))
    p = [(x, y, 0) for x in np.arange(-5.5, -2.4, 0.25) for y in np.arange(-1.5, 1.6, 0.25) if abs(np.hypot(x + 4, y) - 0.6) > 0.15 and x < -3.7]
    assert all(np.abs(px(a, q) - px(b, q)).max() < 12 for q in p), max(p, key=lambda q: np.abs(px(a, q) - px(b, q)).max())
    assert px(b, (4, 0))[0] > 150 and px(b, (4, 1.2))[0] > 100


FOLLOW = {
    "sphere": lambda sp, F: sp.sphere(F(lambda a: .3 + a / 4), center=F(lambda a: (a, 0, a / 2))),
    "torus": lambda sp, F: sp.torus(F(lambda a: 1 + a / 3), F(lambda a: .2 + a / 6), center=F(lambda a: (a, 0, a / 2))),
    "cylinder": lambda sp, F: sp.cylinder(F(lambda a: .3 + a / 3), F(lambda a: 1 + a / 2), center=F(lambda a: (a, 0, a / 2)), r2=F(lambda a: .1 + a / 2)),
    "cone": lambda sp, F: sp.cone(F(lambda a: .5 + a / 3), 1, center=F(lambda a: (a, 0, 0))),
    "turned": lambda sp, F: sp.cylinder(.3, 2, center=F(lambda a: (a, 0, a / 2))).rotate(60 * DEG, RIGHT).scale(1.2),
    "box": lambda sp, F: sp.box(F(lambda a: (1, 1 + a / 2, 1)), center=F(lambda a: (a, 0, 0))),
    "ball": lambda sp, F: sp.ball(F(lambda a: (a, 0, a / 2)), F(lambda a: .2 + a / 2)),
    "balls": lambda sp, F: sp.balls([(0, 0, 0), (2, 0, 0)], F(lambda a: a / 2), sizes=[1, 2]),
    "dot": lambda sp, F: sp.dot(F(lambda a: (a, 0, a / 2)), radius=F(lambda a: .1 + a / 4)),
    "plane": lambda sp, F: sp.plane(z=F(lambda a: a), opacity=.8),
    "floor": lambda sp, F: sp.floor(4, z=F(lambda a: -a), mesh_opacity=1),
    "solid": lambda sp, F: sp.solid("icosahedron", F(lambda a: .5 + a / 2)),
    "columns": lambda sp, F: sp.columns(lambda x, y: 0 * x + 1, n=(3, 3), floor=F(lambda a: -a), gap=F(lambda a: a / 3)),
    "tube": lambda sp, F: sp.tube(lambda t: (3 * t - 1, 0 * t, 0 * t), r=F(lambda a: .1 + a / 5)),
    "revolve": lambda sp, F: sp.revolve(lambda x: 1 + 0 * x, (0, F(lambda a: .5 + a))),
    "panel": lambda sp, F: sp.panel(Square(1, fill_opacity=1), at=F(lambda a: (a, 0, a)), normal=F(lambda a: (a, 0, 1)), scale=F(lambda a: 1 + a / 3)),
    "earth": lambda sp, F: sp.earth(.8, center=F(lambda a: (a, 0, a / 2))).globe,
}


def test_everything_follows_a_function():
    """Made from functions of a tracker that then moves, each looks like one made at the new value; and a video draws every step of the way."""
    import tempfile

    def f(s, make, fixed=None):
        sp, x = Space(zoom=.6), ValueTracker(0.0)
        s.add(make(sp, (lambda g: lambda: g(x())) if fixed is None else (lambda g: g(fixed))), sp)
        s.wait(.5)
        s.play(x.to(1.5), run_time=1)
        s.wait(.5)
    for name, make in FOLLOW.items():
        s = build(lambda s: f(s, make))[0]
        got, want = ([render.frame(z, t, W).astype(int) for z, t in zz] for zz in
                     (((s, .2), (s, 1.9)), ((build(lambda s: f(s, make, 0.0))[0], .2), (build(lambda s: f(s, make, 1.5))[0], 1.9))))
        assert np.abs(want[0] - want[1]).max() > 60 * faint(), f"{name}: the test itself shows no difference"
        assert all(np.abs(a - b).max() < 30 for a, b in zip(got, want)), f"{name} doesn't follow: off by {[int(np.abs(a - b).max()) for a, b in zip(got, want)]}"
        with tempfile.TemporaryDirectory() as d:
            n, k = render.render_scene(s, os.path.join(d, "x.mp4"), 30, 90)
        assert n == 60 and 27 <= k <= 36, f"{name}: {k} pictures drawn in a second of motion"      # and none while it stands still


def test_a_tracker_itself_and_loops():
    def f(s):
        sp, r = Space(theta=0, phi=0, persp=0), ValueTracker(.2)
        s.add(sp.sphere(r, (-3, 0, 0), color=RED, mesh=False), sp.tube(lambda t: (0 * t, 2 * t - 1, 0 * t), r=r, color=GREEN),
              *[sp.sphere(.5, lambda: (2 * i, r(), 0), color=BLUE, mesh=False) for i in (1, 2)], sp)
        s.play(r.to(1), run_time=1)
        s.wait(.5)
    s = build(f)[0]
    a, b = render.frame(s, 0, W), render.frame(s, 1.3, W)
    assert px(a, (-3.7, 0)).max() < 40 < px(b, (-3.7, 0))[0], "the tracker is the radius"
    assert px(a, (.6, 0)).max() < 40 < px(b, (.6, 0))[1], "and the tube's too"
    assert px(b, (2, 1))[2] > 100 and px(b, (4, 1))[2] > 100, "each function kept its own loop variable"


def test_night_on_an_earth_away_from_the_middle():
    def f(s):
        sp = Space(theta=0, phi=90 * DEG, persp=0)      # seen from -y
        e = sp.earth(1, center=(3, 0, 0), grid=False, land="#FFFFFF", sea="#FFFFFF")
        s.add(e, e.night((1, 0, 0), opacity=1), sp)
        s.wait(1)
    im = render.frame(build(f)[0], .5, W)
    assert px(im, (3.5, 0)).mean() > 3 * max(1, px(im, (2.5, 0)).mean()), "the sun is on the right: the left half is dark"


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
