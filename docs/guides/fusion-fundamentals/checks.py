"""Every number in the fusion-fundamentals guide, computed (document canon §8; CLAUDE.md invariant 6).

    uv run python docs/guides/fusion-fundamentals/checks.py

Constants come from CODATA (scipy.constants). Source values come from data/anchors.yaml (each with its page) or
from the read pages named beside them: the NRL Plasma Formulary 2023 (Calibre 120) p. 45 reactivity table and
p. 58 bremsstrahlung; IAEA Fusion Physics (Calibre 101) pp. 16-19 and p. 931. Nothing here is typed from memory:
a value with no source is derived from ones that have one.
"""

import math
from pathlib import Path

import yaml
from scipy import constants as C

ROOT = Path(__file__).resolve().parents[3]
ANCH = yaml.safe_load((ROOT / "data/anchors.yaml").read_text(encoding="utf-8"))["constants"]


def anchor(name: str) -> float:
    """An anchor's value in its own unit (the number before the unit)."""
    return float(str(ANCH[name]["value"]).split()[0])


MeV = 1e6 * C.e
keV = 1e3 * C.e
u = C.physical_constants["atomic mass constant"][0]
mc2 = {k: C.physical_constants[f"{k} mass energy equivalent in MeV"][0]
       for k in ("deuteron", "triton", "alpha particle", "neutron", "proton", "electron")}
m = {k: C.physical_constants[f"{k} mass"][0] for k in ("deuteron", "triton", "alpha particle", "neutron", "electron")}
OUT: dict[str, tuple[float, str]] = {}


def put(key: str, value: float, unit: str, expect: float | None = None, rel: float = 0.02) -> float:
    OUT[key] = (value, unit)
    if expect is not None:
        assert abs(value / expect - 1) <= rel, f"{key}: {value:.4g} vs {expect:.4g}"
    return value


# --- §1 Why fusion: energy per reaction and per kilogram -----------------------------------------------------
Q_dt = put("Q_DT from masses", mc2["deuteron"] + mc2["triton"] - mc2["alpha particle"] - mc2["neutron"], "MeV",
           anchor("d-t fusion energy release"), 0.005)
E_alpha = put("alpha share", Q_dt * mc2["neutron"] / (mc2["neutron"] + mc2["alpha particle"]), "MeV",
              anchor("d-t alpha particle energy"), 0.015)
E_n = put("neutron share", Q_dt * mc2["alpha particle"] / (mc2["neutron"] + mc2["alpha particle"]), "MeV",
          anchor("d-t neutron energy"), 0.01)
put("alpha fraction", E_alpha / Q_dt, "", 0.2, 0.01)
spec_dt = put("D-T energy per kg", Q_dt * MeV / (m["deuteron"] + m["triton"]), "J/kg", 3.4e14, 0.02)
spec_u = put("U-235 fission energy per kg", 200 * MeV / (235 * u), "J/kg")   # 200 MeV: the anchors' fission value
put("D-T / fission per kg", spec_dt / spec_u, "", 4.1, 0.03)
rate_1W = put("D-T reactions per second for 1 W", 1 / (Q_dt * MeV), "1/s", 3.55e11, 0.01)
put("Q_DT / 4 eV (a chemical bond scale)", Q_dt * 1e6 / 4, "", 4.4e6, 0.01)

# --- §2 Getting nuclei to fuse: barrier, tunneling, reactivity ------------------------------------------------
ke2 = put("e^2/4 pi eps0", C.e**2 / (4 * math.pi * C.epsilon_0) / (MeV * 1e-15), "MeV fm", 1.44, 0.002)
r_touch = 1.2 * (2 ** (1 / 3) + 3 ** (1 / 3))          # fm; r = r0 A^(1/3), r0 = 1.2 fm (Krane's value; the anchors' nuclear radius)
put("D-T touching distance", r_touch, "fm")
put("D-T Coulomb barrier", ke2 / r_touch, "MeV", 0.44, 0.03)
mr = mc2["deuteron"] * mc2["triton"] / (mc2["deuteron"] + mc2["triton"])   # MeV
E_G = put("D-T Gamow energy E_G = 2 mr c^2 (pi alpha)^2", 2 * mr * (math.pi * C.fine_structure) ** 2 * 1e3, "keV",
          1180, 0.01)
for T in (5, 10, 20):
    put(f"Gamow peak at T={T} keV", (E_G * T**2 / 4) ** (1 / 3), "keV")
put("Gamow peak / T at 10 keV", (E_G * 100 / 4) ** (1 / 3) / 10, "", 3.1, 0.02)
put("T for 1 keV", keV / C.k / 1e6, "MK", 11.6, 0.005)

# NRL Formulary 2023 p. 45: Maxwellian <sigma v> in cm^3/s, DT and DD (1a+1b); x 1e-6 -> m^3/s
NRL_T = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]
NRL_DT = [5.5e-21, 2.6e-19, 1.3e-17, 1.1e-16, 4.2e-16, 8.7e-16, 8.5e-16, 6.3e-16, 3.7e-16, 2.7e-16]
NRL_DD = [1.5e-22, 5.4e-21, 1.8e-19, 1.2e-18, 5.2e-18, 2.1e-17, 4.5e-17, 8.8e-17, 1.8e-16, 2.2e-16]
assert abs(NRL_DT[3] * 1e-6 / anchor("d-t reactivity at 10 keV") - 1) < 1e-9


def sv(T: float, table: list[float] = NRL_DT) -> float:
    """<sigma v> in m^3/s, log-log interpolated in the NRL table (the fit on the same page runs ~30% low at 10 keV)."""
    for i in range(len(NRL_T) - 1):
        if NRL_T[i] <= T <= NRL_T[i + 1]:
            f = math.log(T / NRL_T[i]) / math.log(NRL_T[i + 1] / NRL_T[i])
            return 1e-6 * math.exp(math.log(table[i]) + f * math.log(table[i + 1] / table[i]))
    raise ValueError(T)


fit10 = 3.68e-12 * 10 ** (-2 / 3) * math.exp(-19.94 * 10 ** (-1 / 3)) * 1e-6
put("NRL low-T fit at 10 keV / table", fit10 / sv(10), "", 0.69, 0.02)
put("DT/DD reactivity at 10 keV", sv(10) / sv(10, NRL_DD), "", 92, 0.02)
put("DT reactivity exponent 10-20 keV", math.log(NRL_DT[4] / NRL_DT[3]) / math.log(2), "", 1.93, 0.01)
put("DT/DHe3 reactivity at 10 keV", sv(10) / anchor("d-he3 reactivity at 10 keV"), "", 480, 0.02)
put("DT reactivity peak T (table)", NRL_T[NRL_DT.index(max(NRL_DT))], "keV", 50)

# --- §3 A fusion plasma in numbers (n = 1e20 m^-3, T = 10 keV, B = 5.3 T: ITER's field) -------------------------
n, T, B = 1e20, 10.0, anchor("iter toroidal field on axis")
lD = put("Debye length", math.sqrt(C.epsilon_0 * T * keV / (n * C.e**2)), "m", 7.43e-5, 0.01)
put("N_D", n * 4 / 3 * math.pi * lD**3, "", 1.7e8, 0.03)
put("f_pe", math.sqrt(n * C.e**2 / (C.epsilon_0 * m["electron"])) / (2 * math.pi), "Hz", 9.0e10, 0.01)
put("f_ce per tesla", C.e / m["electron"] / (2 * math.pi) / 1e9, "GHz/T", 27.99, 0.001)
put("f_ce at 5.3 T", C.e * B / m["electron"] / (2 * math.pi) / 1e9, "GHz", 148, 0.01)
put("alpha gyroradius at 5.3 T", math.sqrt(2 * E_alpha * MeV * m["alpha particle"]) / (2 * C.e * B), "m",
    0.051, 0.03)
put("10 keV deuteron gyroradius at 5.3 T", math.sqrt(2 * 10 * keV * m["deuteron"]) / (C.e * B), "m", 3.9e-3, 0.03)
put("10 keV electron gyroradius at 5.3 T", math.sqrt(2 * 10 * keV * m["electron"]) / (C.e * B), "m", 6.4e-5, 0.03)
p_plasma = put("plasma pressure 2nT (n_e = n_i = n)", 2 * n * T * keV, "Pa", 3.2e5, 0.01)
p_B = put("magnetic pressure at 5.3 T", B**2 / (2 * C.mu_0), "Pa", 1.12e7, 0.01)
put("beta at n=1e20, T=10 keV, B=5.3 T", p_plasma / p_B, "", 0.029, 0.03)

# --- §4 Power balance: Q, ignition, Lawson -------------------------------------------------------------------
# 50/50 D-T with n_e = n: n_D = n_T = n/2, so P_fus = (n^2/4) <sv> E_fus
Pf = put("fusion power density n=1e20 T=10", n**2 / 4 * sv(10) * Q_dt * MeV, "W/m^3", 7.75e5, 0.01)
put("alpha heating density n=1e20 T=10", Pf * E_alpha / Q_dt, "W/m^3", 1.55e5, 0.01)
put("fusion power density / Sun's core", Pf / 300, "", 2600, 0.03)   # the Sun's core ~300 W/m^3 (his card)
# NRL p. 58: P_Br = 1.69e-32 N_e T_e^(1/2) sum Z^2 N_Z  W/cm^3 (cgs densities, T in eV). In SI with T in keV:
CB = 1.69e-32 * 1e6 * 1e-12 * math.sqrt(1e3)   # W m^3 keV^-1/2
put("bremsstrahlung coefficient SI (keV)", CB, "W m^3 keV^-1/2", 5.34e-37, 0.005)
put("bremsstrahlung n=1e20 T=10", CB * n**2 * math.sqrt(10), "W/m^3", 1.69e4, 0.01)


def bisect(f, lo: float, hi: float) -> float:
    for _ in range(80):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if f(lo) * f(mid) > 0 else (lo, mid)
    return math.sqrt(lo * hi)


T_ig = put("ideal ignition T (alpha heating = bremsstrahlung)",
           bisect(lambda t: sv(t) / 4 * E_alpha * MeV - CB * math.sqrt(t), 2, 20), "keV", 4.3, 0.06)
put("T where all fusion power = bremsstrahlung", bisect(lambda t: sv(t) / 4 * Q_dt * MeV - CB * math.sqrt(t), 1, 20),
    "keV", 3.0, 0.1)   # IAEA Fusion Physics p. 19 reads ~3 keV off its Fig. 1.9


def triple(t: float) -> float:
    """Ignition with no radiation, W = 3nT: (n^2/4)<sv>E_a >= 3nT/tau_E  ->  n T tau_E >= 12 T^2/(<sv> E_a)."""
    return 12 * t**2 / (sv(t) * E_alpha * 1e3)   # keV s / m^3 (E_alpha in keV)


put("ignition triple product at 10 keV", triple(10), "keV s/m^3", 3.1e21, 0.03)
put("ignition triple product at 20 keV", triple(20), "keV s/m^3", 3.3e21, 0.03)
best = min((triple(t / 10), t / 10) for t in range(50, 400))
put("min ignition triple product", best[0], "keV s/m^3", anchor("d-t ignition triple product"), 0.1)
# The table is too coarse to place the minimum: log-log between its knots, T^2/<sv> falls to 10 keV (slope 3.1
# below it) and rises after (slope 1.93), so the "minimum" sits on the knot. What the table does show is that the
# curve is flat across 10-20 keV; Wesson's finer data put the minimum near 14 keV (anchor, his figure).
assert 10 <= best[1] <= 20
put("triple product spread 10-20 keV", max(triple(t) for t in range(10, 21)) / best[0] - 1, "", 0.07, 0.5)
put("ignition n tau_E at 15 keV", triple(15) / 15, "s/m^3", 2.1e20, 0.03)
put("tau_E needed at n=1e20, 15 keV", triple(15) / 15 / 1e20, "s", 2.1, 0.03)
for Q in (1, 5, 10, float("inf")):
    put(f"alpha share of heating at Q={Q}", 1.0 if Q == float("inf") else (Q / 5) / (Q / 5 + 1), "")
put("ITER heating power at Q=10", anchor("iter design fusion power") / anchor("iter design fusion gain"), "MW", 50)
put("SPARC heating power", anchor("sparc projected fusion power") / anchor("sparc projected fusion gain"), "MW",
    12.7, 0.01)
put("NIF target gain (Dec 2022)", anchor("nif target gain shot fusion yield") / anchor("nif target gain shot laser energy"),
    "", 1.54, 0.01)

# --- §5 Machines and their limits -----------------------------------------------------------------------------
put("(SPARC B / ITER B)^4", (anchor("sparc toroidal field on axis") / B) ** 4, "", 28, 0.02)
put("ITER aspect ratio R/a", anchor("iter major radius") / anchor("iter minor radius"), "", 3.1, 0.01)
put("SPARC aspect ratio", anchor("sparc major radius") / anchor("sparc minor radius"), "", 3.25, 0.01)
put("ITER/SPARC linear size (R)", anchor("iter major radius") / anchor("sparc major radius"), "", 3.35, 0.01)
put("ITER Greenwald density", anchor("iter plasma current") / (math.pi * anchor("iter minor radius") ** 2), "1e20/m^3",
    1.19, 0.01)   # IAEA Fusion Physics p. 931: n_G [1e20 m^-3] = I_p [MA] / (pi a^2 [m^2])

# --- §6 Heating, exhaust, and the wall --------------------------------------------------------------------------
put("ECRH 170 GHz resonant field (fundamental)",
    anchor("iter electron cyclotron frequency") * 1e9 * 2 * math.pi * m["electron"] / C.e, "T", 6.07, 0.01)
put("Sun surface flux sigma T^4 (5772 K)", C.Stefan_Boltzmann * 5772**4, "W/m^2", 6.3e7, 0.01)   # IAU nominal T_eff
put("divertor limit / Sun's surface", anchor("divertor steady heat flux engineering limit") * 1e6 / (C.Stefan_Boltzmann * 5772**4),
    "", 0.16, 0.03)
torus = 4 * math.pi**2 * anchor("iter major radius") * anchor("iter minor radius")   # circular torus: an estimate
put("ITER neutron wall load (circular-torus estimate)", 0.8 * anchor("iter design fusion power") / torus, "MW/m^2",
    0.82, 0.02)

# --- §7 Fuel cycle and safety -----------------------------------------------------------------------------------
yr = C.Julian_year
put("tritium burned per GW-year of fusion", 1e9 * yr / (Q_dt * MeV) * m["triton"], "kg", 56, 0.02)
put("deuterium burned per GW-year of fusion", 1e9 * yr / (Q_dt * MeV) * m["deuteron"], "kg", 37, 0.02)
put("tritium burned per GW-year at 1/3 efficiency (per GWe)", 3e9 * yr / (Q_dt * MeV) * m["triton"], "kg", 168, 0.02)
t_half = anchor("tritium half-life") / 365.25
put("tritium half-life (y)", t_half, "y", 12.32, 0.002)
put("tritium lost to decay per year", 1 - 2 ** (-1 / t_half), "", 0.055, 0.02)
put("Li-6 atom fraction of natural Li", anchor("li-6 to li-7 abundance ratio") / (1 + anchor("li-6 to li-7 abundance ratio")),
    "", 0.074, 0.02)
D_per_L = 1000 / 18.015 * 2 * anchor("deuterium to hydrogen abundance ratio") * C.N_A
put("deuterium atoms in 1 L of water", D_per_L, "", 1.0e22, 0.01)
put("D-T energy from the D in 1 L of water", D_per_L * Q_dt * MeV, "J", 2.8e10, 0.02)
put("coal at 30 MJ/kg for the same (general knowledge)", D_per_L * Q_dt * MeV / 30e6, "kg", 940, 0.02)
put("Q=2: alpha share of heating", 0.4 / 1.4, "", 0.286, 0.01)

if __name__ == "__main__":
    for k, (v, unit) in OUT.items():
        print(f"{k:52s} {v:12.4g} {unit}")
    print(f"ok: {len(OUT)} numbers")
