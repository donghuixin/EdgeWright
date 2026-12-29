"""Worst-case interval verification: missing min/max tolerance bounds return 'unknown', never fabricated 'pass'."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any


@dataclass(frozen=True)
class Bounds:
    lo: float
    nom: float
    hi: float


def _extract_bounds(params: dict[str, Any], key: str, missing: list[str], *, positive: bool = True) -> Bounds | None:
    raw = params.get(key)
    if raw is None:
        missing.append(f"{key} (未提供)")
        return None
    if isinstance(raw, dict):
        if "min" not in raw or "max" not in raw:
            missing.append(f"{key} (缺少 min/max 上下界，仅有标称值无法做最坏角判定)")
            return None
        lo, hi = raw["min"], raw["max"]
        if type(lo) not in (int, float) or type(hi) not in (int, float):
            raise ValueError(f"{key}: min/max must be numbers")
        if not (math.isfinite(lo) and math.isfinite(hi)) or lo > hi:
            raise ValueError(f"{key}: invalid interval [{lo}, {hi}]")
        if positive and lo <= 0:
            raise ValueError(f"{key}: min must be > 0")
        nom = float(raw.get("nom", 0.5 * (lo + hi)))
        return Bounds(float(lo), nom, float(hi))
    # Scalar number supplied without tolerance -> refuse worst-case signoff!
    missing.append(f"{key} (仅提供了单点标称值 {raw!r}，缺少 {{\"min\": ..., \"max\": ...}} 区间)")
    return None


def _extract_resistor(params: dict[str, Any], key: str, missing: list[str]) -> Bounds | None:
    raw = params.get(key)
    if raw is None:
        missing.append(f"{key} (未提供)")
        return None
    if isinstance(raw, dict):
        if "nom" in raw and "tol_pct" in raw:
            nom = float(raw["nom"])
            tol = float(raw["tol_pct"]) / 100.0
            if nom <= 0 or tol < 0 or tol >= 1:
                raise ValueError(f"{key}: invalid resistor nom/tol_pct")
            return Bounds(nom * (1.0 - tol), nom, nom * (1.0 + tol))
        return _extract_bounds(params, key, missing, positive=True)
    missing.append(f"{key} (仅提供了标称阻值 {raw!r}，需提供 {{\"nom\": ..., \"tol_pct\": ...}} 或 min/max)")
    return None


# Typical Class-II MLCC DC-bias retention curve exponent by package size (0201..1206)
MLCC_BIAS_ALPHA: dict[str, float] = {
    "0201": 0.72,
    "0402": 0.62,
    "0603": 0.48,
    "0805": 0.36,
    "1206": 0.28,
}


def verify_interval_circuit(kind: str, params: dict[str, Any]) -> dict[str, Any]:
    """
    Supported `kind`:
      - "voltage_divider": vin, r_top, r_bot, target_v ({min, max})
      - "ldo_thermal": vin, vout, iload_a, dropout_max_v, theta_ja_c_per_w, ta_max_c, tj_max_limit_c, iq_max_a?
      - "mlcc_derating": c_nom_uf, tol_pct, dielectric ("C0G"|"X7R"|"X5R"), package ("0402"..), v_bias, v_rated, min_effective_uf
      - "buck_inductor": vin, vout, fsw_hz, l_uh ({min, nom, max} or {nom, tol_pct}), iload_max_a, isat_min_a
    """
    kind = kind.strip().lower()
    missing: list[str] = []
    checks: list[dict[str, Any]] = []

    if kind == "voltage_divider":
        vin = _extract_bounds(params, "vin", missing)
        r_top = _extract_resistor(params, "r_top", missing)
        r_bot = _extract_resistor(params, "r_bot", missing)
        target = _extract_bounds(params, "target_v", missing)
        if missing:
            return {
                "kind": kind,
                "verdict": "unknown",
                "missing_bounds": missing,
                "checks": [],
                "summary": f"缺少 {len(missing)} 项上下界参数，无法签发最坏角结论",
            }
        assert vin and r_top and r_bot and target
        vout_min = vin.lo * (r_bot.lo / (r_top.hi + r_bot.lo))
        vout_nom = vin.nom * (r_bot.nom / (r_top.nom + r_bot.nom))
        vout_max = vin.hi * (r_bot.hi / (r_top.lo + r_bot.hi))
        i_bleed_max_ua = (vin.hi / (r_top.lo + r_bot.lo)) * 1e6

        low_ok = vout_min >= target.lo - 1e-12
        high_ok = vout_max <= target.hi + 1e-12
        checks.append(
            {
                "metric": "vout_min_v",
                "worst": round(vout_min, 5),
                "nominal": round(vout_nom, 5),
                "limit": target.lo,
                "margin": round(vout_min - target.lo, 5),
                "passed": low_ok,
            }
        )
        checks.append(
            {
                "metric": "vout_max_v",
                "worst": round(vout_max, 5),
                "nominal": round(vout_nom, 5),
                "limit": target.hi,
                "margin": round(target.hi - vout_max, 5),
                "passed": high_ok,
            }
        )
        passed = low_ok and high_ok
        return {
            "kind": kind,
            "verdict": "pass" if passed else "fail",
            "missing_bounds": [],
            "checks": checks,
            "bleed_current_max_ua": round(i_bleed_max_ua, 3),
            "summary": f"Vout 区间 [{vout_min:.4f}, {vout_max:.4f}] V vs 目标 [{target.lo:.4f}, {target.hi:.4f}] V",
        }

    if kind == "ldo_thermal":
        vin = _extract_bounds(params, "vin", missing)
        vout = _extract_bounds(params, "vout", missing)
        for scalar_key in ("iload_max_a", "dropout_max_v", "theta_ja_c_per_w", "ta_max_c", "tj_max_limit_c"):
            if scalar_key not in params or type(params[scalar_key]) not in (int, float):
                missing.append(f"{scalar_key} (未提供最坏值)")
        if missing:
            return {
                "kind": kind,
                "verdict": "unknown",
                "missing_bounds": missing,
                "checks": [],
                "summary": f"缺少 {len(missing)} 项容差或热阻参数",
            }
        assert vin and vout
        iload = float(params["iload_max_a"])
        vdo = float(params["dropout_max_v"])
        theta_ja = float(params["theta_ja_c_per_w"])
        ta_max = float(params["ta_max_c"])
        tj_lim = float(params["tj_max_limit_c"])
        iq_max = float(params.get("iq_max_a", 0.001))

        headroom_min = vin.lo - vout.hi
        pd_max = max(0.0, (vin.hi - vout.lo) * iload + vin.hi * iq_max)
        tj_worst = ta_max + pd_max * theta_ja

        do_ok = headroom_min >= vdo - 1e-12
        th_ok = tj_worst <= tj_lim + 1e-12
        checks.append(
            {
                "metric": "dropout_headroom_v",
                "worst": round(headroom_min, 4),
                "limit": vdo,
                "margin": round(headroom_min - vdo, 4),
                "passed": do_ok,
            }
        )
        checks.append(
            {
                "metric": "junction_temp_c",
                "worst": round(tj_worst, 2),
                "limit": tj_lim,
                "margin": round(tj_lim - tj_worst, 2),
                "passed": th_ok,
            }
        )
        return {
            "kind": kind,
            "verdict": "pass" if (do_ok and th_ok) else "fail",
            "missing_bounds": [],
            "checks": checks,
            "pd_worst_w": round(pd_max, 4),
            "summary": f"最小压差余量 {headroom_min - vdo:+.3f} V，最高结温 {tj_worst:.1f} °C (上限 {tj_lim:.1f} °C)",
        }

    if kind == "mlcc_derating":
        required = ("c_nom_uf", "tol_pct", "dielectric", "package", "v_bias_max", "v_rated", "min_effective_uf")
        for k in required:
            if k not in params:
                missing.append(f"{k} (未提供)")
        if missing:
            return {
                "kind": kind,
                "verdict": "unknown",
                "missing_bounds": missing,
                "checks": [],
                "summary": f"缺少 {len(missing)} 项电容偏压降额输入",
            }
        c_nom = float(params["c_nom_uf"])
        tol = float(params["tol_pct"]) / 100.0
        diel = str(params["dielectric"]).strip().upper()
        pkg = str(params["package"]).strip()
        v_bias = float(params["v_bias_max"])
        v_rated = float(params["v_rated"])
        min_req = float(params["min_effective_uf"])

        if v_rated <= 0 or c_nom <= 0:
            raise ValueError("v_rated and c_nom_uf must be positive")

        v_ok = v_bias <= 0.8 * v_rated + 1e-12
        ratio = min(1.2, max(0.0, v_bias / v_rated))
        if diel in ("C0G", "NP0"):
            dc_factor = 1.0
            temp_factor = 0.995
        elif diel in ("X7R", "X7S"):
            alpha = MLCC_BIAS_ALPHA.get(pkg, 0.55)
            dc_factor = max(0.18, 1.0 - alpha * (ratio ** 1.35))
            temp_factor = 0.85
        elif diel in ("X5R",):
            alpha = MLCC_BIAS_ALPHA.get(pkg, 0.55) + 0.08
            dc_factor = max(0.15, 1.0 - alpha * (ratio ** 1.25))
            temp_factor = 0.82
        else:
            return {
                "kind": kind,
                "verdict": "unknown",
                "missing_bounds": [f"dielectric={diel} (需要提供原厂实测偏压曲线系数)"],
                "checks": [],
                "summary": f"介质 {diel} 未内置通用保守降额模型，需提供原厂偏压数据",
            }

        # Allow explicit datasheet override if provided
        if "measured_dc_retention" in params:
            dc_factor = float(params["measured_dc_retention"])

        c_eff_min = c_nom * (1.0 - tol) * dc_factor * temp_factor
        cap_ok = c_eff_min >= min_req - 1e-12
        checks.append(
            {
                "metric": "voltage_derating_80pct_v",
                "worst": round(v_bias, 3),
                "limit": round(0.8 * v_rated, 3),
                "margin": round(0.8 * v_rated - v_bias, 3),
                "passed": v_ok,
            }
        )
        checks.append(
            {
                "metric": "effective_capacitance_min_uf",
                "worst": round(c_eff_min, 4),
                "limit": min_req,
                "margin": round(c_eff_min - min_req, 4),
                "passed": cap_ok,
            }
        )
        return {
            "kind": kind,
            "verdict": "pass" if (v_ok and cap_ok) else "fail",
            "missing_bounds": [],
            "checks": checks,
            "dc_retention_factor": round(dc_factor, 3),
            "summary": f"{pkg} {diel} {c_nom:g}µF/{v_rated:g}V 在 {v_bias:g}V 偏压下最坏实效容量 {c_eff_min:.3f} µF (要求 >= {min_req:g} µF)",
        }

    if kind == "buck_inductor":
        vin = _extract_bounds(params, "vin", missing)
        vout = _extract_bounds(params, "vout", missing)
        ind = _extract_resistor(params, "l_uh", missing)
        for k in ("fsw_hz", "iload_max_a", "isat_min_a"):
            if k not in params or type(params[k]) not in (int, float):
                missing.append(f"{k} (未提供)")
        if missing:
            return {
                "kind": kind,
                "verdict": "unknown",
                "missing_bounds": missing,
                "checks": [],
                "summary": f"缺少 {len(missing)} 项电感饱和与纹波核算参数",
            }
        assert vin and vout and ind
        fsw = float(params["fsw_hz"])
        iload = float(params["iload_max_a"])
        isat = float(params["isat_min_a"])
        if vin.lo <= vout.hi:
            return {
                "kind": kind,
                "verdict": "fail",
                "missing_bounds": [],
                "checks": [{"metric": "vin_above_vout", "worst": vin.lo - vout.hi, "limit": 0.0, "margin": vin.lo - vout.hi, "passed": False}],
                "summary": f"降压输入下限 {vin.lo} V 不高于输出上限 {vout.hi} V",
            }
        # Worst-case ripple occurs at highest Vin, lowest L
        duty_at_hi_vin = vout.hi / vin.hi
        delta_i_max = (vout.hi * (1.0 - duty_at_hi_vin)) / (fsw * (ind.lo * 1e-6))
        ipeak_max = iload + 0.5 * delta_i_max
        safe_isat_limit = 0.85 * isat
        sat_ok = ipeak_max <= safe_isat_limit + 1e-12
        checks.append(
            {
                "metric": "inductor_peak_current_a",
                "worst": round(ipeak_max, 4),
                "limit": round(safe_isat_limit, 4),
                "margin": round(safe_isat_limit - ipeak_max, 4),
                "passed": sat_ok,
            }
        )
        return {
            "kind": kind,
            "verdict": "pass" if sat_ok else "fail",
            "missing_bounds": [],
            "checks": checks,
            "ripple_current_max_a": round(delta_i_max, 4),
            "summary": f"最坏峰值电感电流 {ipeak_max:.3f} A vs 85% 饱和门限 {safe_isat_limit:.3f} A (纹波 ΔI={delta_i_max:.3f} A)",
        }

    raise ValueError(f"Unsupported interval verification kind {kind!r}")
