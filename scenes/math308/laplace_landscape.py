"""The Laplace transform as a landscape: |F(s)| over the s-plane, where poles are towers and zeros are pits.

From Aman's Desmos graph (the selector over nine transforms, z = |F(s)|), carried over by amanim.desmos: the block
between the "from Desmos" lines is that translator's output, pasted unedited, and his Desmos camera is the view the
landscape is shown from.

What's computed:
- |F(s)| on the s-plane from his Desmos math (complex arithmetic in numpy), drawn as a wireframe whose lines are
  the plane's own grid lifted to that height. Heights are compressed smoothly above Z_CAP (tanh), since a pole is
  infinitely tall; below about 1 they're true to 2%.
- The poles and zeros aren't typed in: they're found from F itself, by Newton's method on 1/F (poles) or F (zeros),
  started from the local maxima and minima of |F| on a 201×201 grid.
- The last transform is checked against the motion it claims to be: y'' + 2y' + 4y = sin t from rest, integrated
  with RK4, then Laplace-transformed numerically (trapezoid, ∫₀⁴⁰ y e^{-st} dt) and compared with his F₉ at
  s = 1 + 0.5i. Its poles are also checked against the roots of the ODE's characteristic polynomials.

Motion rule: the sparks pulse on self.clock(), and the landscape changes by Transform, so each grid line keeps its
identity while it rises and falls.
"""

from amanim import pulse, settle, spark, wireframe
from amanim.desmos import desmos_view
from amanim.plots import plot_axes, rk4
from mn_style import *

CLIP = {
    "title": "The Laplace transform as a landscape",
    "courses": ["math308"],
    "topics": ["math::differential-equations::laplace"],
    "watch_for": "Height is |F(s)|. Poles are towers, and where a tower stands says the motion: on the iω axis it "
                 "never decays, left of it it dies away. Differentiating pins it to 0 at s = 0; a delay raises a wall "
                 "toward Re s < 0.",
    "cards": [1793231959381],  # the Laplace transform at s = σ + iω, as a Fourier transform
    "scene": "LaplaceLandscape",
    "look": "ethereal",
}

# ── from Desmos (amanim.desmos): the graph's math; parameters live on p ──
import numpy as np
from amanim.desmos import Drawn, Params, idx, lst, pt

p = Params(
    S_elector=1.0,  # 1 .. 9, step 1
)

def F_unctions(s):  # F_{unctions}=\left[\frac{1}{s^{2}+1},\frac{s}{s^{2}+1},\frac{s}{s^{2}-1},\frac{1}{s^{2}+4s},\frac{s}{s^{2}+4s},e^{-s},\frac{e^{-s}}{s},\frac{e^{s}}{s},F_{unction9}\left(s\right)\right]
    return lst(1 / (s**2 + 1), s / (s**2 + 1), s / (s**2 - 1), 1 / (s**2 + 4 * s), s / (s**2 + 4 * s), np.exp(-s), np.exp(-s) / s, np.exp(s) / s, F_unction9(s))

def F(s):  # F\left(s\right)=F_{unctions}\left[S_{elector}\right]
    return idx(F_unctions(s), p.S_elector)

def F_unction9(s):  # F_{unction9}\left(s\right)=\frac{1}{\left(s^{2}+1\right)\left(s^{2}+2s+4\right)}
    return 1 / ((s**2 + 1) * (s**2 + 2 * s + 4))

def expr_4(u, v):  # \left(u,v,\operatorname{abs}\left(F\left(u+iv\right)\right)\right)
    return pt(u, v, np.abs(F(u + 1j * v)))

DRAWN = [
    Drawn('expr_4', 'surface', ('u', 'v'), '#c74440', 'Visualization', False, expr_4, lambda: {'u': (-5, 5), 'v': (-5, 5)}),
]
# ── end of the Desmos block ──

# His Desmos camera (graph.worldRotation3D), as ManimCE angles: phi 51.7°, theta -49.4°.
HOME = desmos_view([-0.5111813124605122, -0.7588423143048281, -0.4035492631781804, 0.595610715123576,
                    -0.6512743984070796, 0.47020158869307294, -0.6196301653576459, -4.556337582185538e-15,
                    0.7848939152387854])

SPAN = 5.0          # his viewport: -5 ≤ σ, ω ≤ 5
K = 0.56            # frame units per unit of s
KZ = 0.55           # frame units per unit of |F|
Z_CAP = 5.0         # |F| compresses smoothly past this: a pole is infinitely tall
N_LINES, SAMPLES = 21, 81   # grid lines every 0.5, so the lines σ = 0 and σ = -1 run through the poles

# The four beats: which of his nine transforms (the selector), its formula, and what it's the transform of.
BEATS = [
    (1, r"F(s)=\frac{1}{s^2+1}", r"\mathcal{L}\{\sin t\}"),
    (2, r"F(s)=\frac{s}{s^2+1}", r"\mathcal{L}\{\cos t\}"),
    (7, r"F(s)=\frac{e^{-s}}{s}", r"\mathcal{L}\{u(t-1)\}"),
    (9, r"F(s)=\frac{1}{(s^2+1)(s^2+2s+4)}", r"y''+2y'+4y=\sin t"),
]


def transform(sel: int):
    """His F with the selector at `sel`, as a plain function of s."""
    def f(s):
        p.S_elector = sel
        with np.errstate(all="ignore"):
            return F(s)
    return f


def squash(a) -> float:
    """|F| to a height: true below about 1, compressed smoothly toward KZ·Z_CAP (a pole's ∞ included)."""
    return float(KZ * Z_CAP * np.tanh(np.nan_to_num(a, nan=np.inf) / Z_CAP))


def landscape(sel: int) -> VGroup:
    """The surface his graph draws (expr_4: (u, v, |F(u+iv)|)), with the selector at `sel`, as a wireframe.
    numpy floats in, so 1/0 at a pole is ∞ as in Desmos (Python's complex would raise)."""
    surface = next(d for d in DRAWN if d.kind == "surface")
    (u0, u1), (v0, v1) = surface.domain().values()
    p.S_elector = sel

    def point(u: float, v: float) -> tuple[float, float, float]:
        with np.errstate(all="ignore"):
            x, y, z = surface.fn(np.float64(u), np.float64(v))
        return K * float(x), K * float(y), squash(z)

    return wireframe(point, (u0, u1), (v0, v1), nu=N_LINES, nv=N_LINES, samples=SAMPLES, color=FLOW,
                     stroke_width=1.6, opacity=0.75)


def newton(g, s: complex, steps: int = 40) -> complex:
    """A root of the analytic function g near s (derivative by a central difference)."""
    for _ in range(steps):
        h = 1e-6
        gs = g(s)
        if gs == 0 or not np.isfinite(gs):     # landed exactly on it: 1/F there is 1/∞, or 0·∞ = nan
            break
        step = gs / ((g(s + h) - g(s - h)) / (2 * h))
        s -= step
        if abs(step) < 1e-13:
            break
    return s


def critical(f, kind: str) -> list[complex]:
    """Poles (kind="pole") or zeros of f inside the viewport: grid extrema of |F|, refined by Newton."""
    xs = np.linspace(-SPAN, SPAN, 201)
    S = xs[None, :] + 1j * xs[:, None]
    with np.errstate(all="ignore"):
        A = np.nan_to_num(np.abs(f(S)), nan=np.inf, posinf=1e300)
    if kind == "zero":
        A = -A
    inner = A[1:-1, 1:-1]
    hood = np.max([A[1 + di:A.shape[0] - 1 + di, 1 + dj:A.shape[1] - 1 + dj]
                   for di in (-1, 0, 1) for dj in (-1, 0, 1) if (di, dj) != (0, 0)], axis=0)
    keep = (inner >= hood) & ((inner > 3.0) if kind == "pole" else (inner > -1e-2))
    g = (lambda s: 1 / f(s)) if kind == "pole" else f
    out: list[complex] = []
    for i, j in zip(*np.nonzero(keep), strict=True):
        with np.errstate(all="ignore"):
            r = newton(g, S[i + 1, j + 1])   # a numpy complex: 1/0 is inf, as in Desmos
            residual = abs(g(r))
        if not np.isfinite(residual):           # exactly on a pole: F is infinite there, which is the point
            residual = 0.0
        if residual < 1e-9 and abs(r.real) < SPAN and abs(r.imag) < SPAN and all(abs(r - q) > 1e-6 for q in out):
            out.append(complex(round(float(r.real), 12), round(float(r.imag), 12)))
    return sorted(out, key=lambda z: (z.real, z.imag))


POLES = {sel: critical(transform(sel), "pole") for sel, _, _ in BEATS}
ZEROS = {sel: critical(transform(sel), "zero") for sel, _, _ in BEATS}

# The driven oscillator, from rest: integrate it, transform it numerically, and hold it to his F9.
DAMP, STIFF, DRIVE = 2.0, 4.0, 1.0
TS, YS = rk4(lambda x, t: (x[1], np.sin(DRIVE * t) - DAMP * x[1] - STIFF * x[0]), (0.0, 0.0), 40.0, dt=0.005)
_s0 = 1 + 0.5j
_num = np.trapezoid(YS[:, 0] * np.exp(-_s0 * TS), TS)
assert abs(_num - F_unction9(_s0)) < 1e-5 * abs(F_unction9(_s0)), "F9 is not the transform of this motion"
_char = np.concatenate([np.roots([1, 0, DRIVE**2]), np.roots([1, DAMP, STIFF])])
assert np.allclose(sorted(POLES[9], key=lambda z: (z.real, z.imag)),
                   sorted(_char, key=lambda z: (z.real, z.imag)), atol=1e-9), "F9's poles aren't the ODE's"
assert [abs(z) for z in POLES[1]] == [1.0, 1.0] and ZEROS[2] == [0j] and POLES[7] == [0j]


def floor_point(z: complex) -> np.ndarray:
    return np.array([K * z.real, K * z.imag, 0.0])


def fmt(z: complex) -> str:
    """-1 ± 1.73i, from a pole's computed value."""
    re = "" if abs(z.real) < 1e-9 else f"{z.real:g}"
    im = f"{abs(z.imag):.3g}".rstrip("0").rstrip(".")
    if abs(z.imag) < 1e-9:
        return re or "0"
    return f"{re} \\pm {'' if im == '1' else im}i".strip()


class LaplaceLandscape(MnScene3D):
    def construct(self) -> None:
        clock = self.clock()

        self.next_section("the s-plane")
        # Top-down first: the grid is the s-plane itself, and the same lines will lift into the landscape.
        self.set_camera_orientation(phi=0, theta=-90 * DEGREES, zoom=0.92)
        flat = wireframe(lambda u, v: (K * u, K * v, 0.0), (-SPAN, SPAN), (-SPAN, SPAN), nu=N_LINES, nv=N_LINES,
                         samples=SAMPLES, color=FLOW, stroke_width=1.6, opacity=0.35)
        axes = VGroup(Line(LEFT * K * SPAN, RIGHT * K * SPAN), Line(DOWN * K * SPAN, UP * K * SPAN))
        axes.set_stroke(MUTED, 2.5, opacity=0.9)
        names = VGroup(self.label(r"\sigma", RIGHT * (K * SPAN + 0.35), color=MUTED),
                       self.label(r"i\omega", UP * (K * SPAN + 0.35), color=MUTED))
        self.play(Create(flat, lag_ratio=0.02), Create(axes), FadeIn(names), run_time=2)
        self.note(r"Every point is a complex number $s=\sigma+i\omega$.")
        self.wait(1.5)

        self.next_section("poles are towers")
        # His own Desmos angle, computed from the graph's rotation matrix; settle eases it in like an arrival.
        self.move_camera(phi=HOME.phi, theta=HOME.theta, zoom=0.92, run_time=2.5, rate_func=settle)
        sel, formula, meaning = BEATS[0]
        land = landscape(sel)
        head = self.pin(tex(formula, "=", meaning, size=SMALL).to_corner(UL, buff=SAFE + 0.1))
        self.play(Transform(flat, land), FadeIn(head), run_time=2.5)
        marks, show = self.marks(sel, clock)
        self.play(show.animate.set_value(1), run_time=0.8)
        self.note(rf"Height is $|F(s)|$. Poles at ${fmt(POLES[sel][1])}$: $\sin t$ never decays.")
        self.wait(2.5)

        for k, label in ((1, "a zero"), (2, "a delay")):
            sel, formula, meaning = BEATS[k]
            self.next_section(label)
            new_head = self.pin(tex(formula, "=", meaning, size=SMALL).to_corner(UL, buff=SAFE + 0.1))
            self.play(Transform(flat, landscape(sel)), show.animate.set_value(0),
                      ReplacementTransform(head, new_head), run_time=2.5)
            self.remove(marks)
            head = new_head
            marks, show = self.marks(sel, clock)
            self.play(show.animate.set_value(1), run_time=0.8)
            if k == 1:
                self.note(r"Differentiating multiplies by $s$: it touches $0$ at $s=0$.")
            else:
                self.note(r"A delay multiplies by $e^{-s}$: a wall rising toward $\sigma<0$.")
            self.wait(2.5)

        self.next_section("the oscillator")
        sel, formula, meaning = BEATS[3]
        new_head = self.pin(tex(formula, size=SMALL).to_corner(UL, buff=SAFE + 0.1))
        self.play(Transform(flat, landscape(sel)), show.animate.set_value(0),
                  ReplacementTransform(head, new_head), run_time=2.5)
        self.remove(marks)
        head = new_head
        marks, show = self.marks(sel, clock)
        self.play(show.animate.set_value(1), run_time=0.8)

        # The motion those four towers stand for: the RK4 solution, beside the landscape.
        ax = plot_axes((0, 16, 4), (-0.4, 0.4, 0.2), x_length=4.2, y_length=1.7, color=MUTED, labels=("t", "y"))
        keep = TS <= 16
        curve = ax.plot_line_graph(TS[keep][::8], YS[keep, 0][::8], add_vertex_dots=False, line_color=ACCENT,
                                   stroke_width=3)
        inset = self.pin(VGroup(ax, curve).to_corner(UR, buff=SAFE + 0.15))
        self.play(FadeIn(ax), run_time=0.6)
        self.play(Create(curve), run_time=2.5)
        damped = next(z for z in POLES[sel] if z.real < -1e-9)
        self.note(rf"$\pm i$: the drive. ${fmt(damped)}$: ringing that dies as $e^{{-t}}$.")
        self.wait(3)
        _ = inset

    def marks(self, sel: int, clock) -> tuple[VGroup, ValueTracker]:
        """A spark on the floor under each pole (ACCENT) and zero (GOOD). They
        pulse on the clock, so they come and go through the returned tracker, never FadeIn (it would freeze the
        pulse). Added now, at zero."""
        show = ValueTracker(0)
        group = VGroup()
        # No line up each tower: a pole off the grid lines (F9's) has a tower the wireframe only grazes, and a line
        # to the cap would stand taller than anything drawn.
        for n, z in enumerate(POLES[sel]):
            s = spark(ACCENT, radius=0.06).move_to(floor_point(z))
            s.add_updater(pulse(s, clock, rate=0.7, depth=0.45, phase=n * 0.9, gain=show.get_value))
            group.add(s)
        for z in ZEROS[sel]:
            s = spark(GOOD, radius=0.06).move_to(floor_point(z))
            s.add_updater(pulse(s, clock, rate=0.7, depth=0.45, phase=2.1, gain=show.get_value))
            group.add(s)
        group.update()
        self.add(group)
        return group, show
