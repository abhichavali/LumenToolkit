"""Names from Manim that LTK says another way. Each is a line or two on top of what's there, so a habit doesn't cost a round of fixing."""
import inspect
import math

import numpy as np

from .anim import FlashAround, Transform, WiggleOutThenIn, Write
from .forms import Difference
from .maps import Implicit
from .mob import DOWN, FRAME_HEIGHT, FRAME_WIDTH, ORIGIN, PI, TAU, Group, pt, smooth
from .shapes import Brace, Line, Matrix, Polygon

__all__ = ["FRAME_X_RADIUS", "FRAME_Y_RADIUS", "GREY_BROWN", "DARK_BROWN", "LIGHT_BROWN", "DARK_GREY", "LIGHT_GREY", "DARK_GRAY", "LIGHT_GRAY", "Circumscribe", "Wiggle", "AddTextLetterByLetter", "DecimalMatrix", "MobjectMatrix",
           "sigmoid", "lingering", "exponential_decay", "slow_into", "not_quite_there", "running_start", "ApplyMethod", "ApplyFunction", "ApplyMatrix", "ApplyComplexFunction",
           "ApplyPointwiseFunction", "ScaleInPlace", "FadeToColor", "always", "f_always", "BraceBetweenPoints", "BraceLabel", "Star", "AnnularSector", "TangentLine", "ImplicitFunction", "Cutout"]

FRAME_X_RADIUS, FRAME_Y_RADIUS = FRAME_WIDTH / 2, FRAME_HEIGHT / 2
GREY_BROWN, DARK_BROWN, LIGHT_BROWN = "#736357", "#8B4513", "#CD853F"
DARK_GREY = DARK_GRAY = "#444444"
LIGHT_GREY = LIGHT_GRAY = "#BBBBBB"
Circumscribe, Wiggle, AddTextLetterByLetter, Cutout = FlashAround, WiggleOutThenIn, Write, Difference
DecimalMatrix = MobjectMatrix = Matrix


def sigmoid(x): return 1.0 / (1.0 + np.exp(-np.asarray(x, float)))
def lingering(u): return min(1.0, u / 0.8)
def exponential_decay(u, half_life=0.1): return 1 - math.exp(-u / half_life)
def slow_into(u): return math.sqrt(max(0.0, 1 - (1 - u) ** 2))
def not_quite_there(f=smooth, proportion=0.7): return lambda u: proportion * f(u)
def running_start(u, pull=-0.5): return 3 * u * (1 - u) ** 2 * pull * 0.4 + u ** 3 * (10 - 15 * u + 6 * u * u)


def ApplyMethod(method, *args, **kw):
    """ApplyMethod(m.shift, UP) is m.animate.shift(UP)."""
    if not inspect.ismethod(method):
        raise TypeError("ApplyMethod takes a method of a mob: ApplyMethod(square.shift, UP). Simpler: square.animate.shift(UP)")
    a = method.__self__.animate
    return getattr(a(**kw) if kw else a, method.__name__)(*args)


def ApplyFunction(f, m, **kw): return Transform(m, f(m.copy()), **kw)
def ApplyMatrix(matrix, m, **kw): return ApplyMethod(m.apply_matrix, matrix, **kw)
def ApplyComplexFunction(f, m, **kw): return ApplyMethod(m.apply_complex_function, f, **kw)
def ApplyPointwiseFunction(f, m, **kw): return ApplyMethod(m.apply_function, f, **kw)
def ScaleInPlace(m, k, **kw): return ApplyMethod(m.scale, k, **kw)
def FadeToColor(m, color, **kw): return ApplyMethod(m.set_color, color, **kw)


def always(method, *args, **kw):
    """always(label.next_to, dot, UP) is label.always.next_to(dot, UP)."""
    return getattr(method.__self__.always, method.__name__)(*args, **kw)


def f_always(method, *fs, **kw):
    """f_always(dot.move_to, lambda: p()): the arguments are functions, read for every frame."""
    m, name = method.__self__, method.__name__
    return m.add_updater(lambda x: getattr(x, name)(*[f() for f in fs], **kw))


def BraceBetweenPoints(a, b, direction=None, **kw):
    a, b = pt(a), pt(b)
    if direction is None:
        d = b - a
        direction = np.array([d[1], -d[0], 0.0])
    return Brace(Line(a, b), direction, **kw)


def BraceLabel(m, text, brace_direction=DOWN, **kw):
    b = Brace(m, brace_direction)
    return Group(b, b.get_tex(text, **kw))


def Star(n=5, outer_radius=1.0, inner_radius=None, **kw):
    r = [outer_radius, outer_radius * 0.382 if inner_radius is None else inner_radius]
    return Polygon(*[(r[k % 2] * math.sin(PI * k / n), r[k % 2] * math.cos(PI * k / n), 0) for k in range(2 * n)], **kw)


def AnnularSector(inner_radius=1.0, outer_radius=2.0, angle=TAU / 4, start_angle=0.0, arc_center=ORIGIN, **kw):
    a = np.linspace(start_angle, start_angle + angle, max(8, int(abs(angle) * 40)))
    ring = lambda r, t: np.stack([r * np.cos(t), r * np.sin(t), 0 * t], 1)
    return Polygon(*np.concatenate([ring(outer_radius, a), ring(inner_radius, a[::-1])]), **{"stroke_width": 0, "fill_opacity": 1, **kw}).shift(pt(arc_center))


def TangentLine(m, alpha, length=1.0, d_alpha=1e-3, **kw):
    a, b = pt(m.point_from_proportion(max(0.0, alpha - d_alpha))), pt(m.point_from_proportion(min(1.0, alpha + d_alpha)))
    u = (b - a) / max(np.linalg.norm(b - a), 1e-12) * length / 2
    return Line((a + b) / 2 - u, (a + b) / 2 + u, **kw)


def ImplicitFunction(f, x_range=None, y_range=None, **kw): return Implicit(f, x_range=x_range, y_range=y_range, **kw)
