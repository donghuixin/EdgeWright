"""Headless SPICE testbench runner (`ngspice -b`) with explicit analytical ODE/AC fallback."""

from __future__ import annotations

import math
from pathlib import Path
import shutil
import subprocess
from typing import Any


def _run_ngspice_netlist(netlist: str, out_csv: Path, workdir: Path) -> tuple[bool, list[list[float]]]:
    exe = shutil.which("ngspice")
    if not exe:
        return False, []
    sim_dir = workdir / ".edgewright" / "sim"
    sim_dir.mkdir(parents=True, exist_ok=True)
    cir_file = sim_dir / (out_csv.stem + ".cir")
    cir_file.write_text(netlist, encoding="utf-8")
    proc = subprocess.run([exe, "-b", str(cir_file)], cwd=sim_dir, capture_output=True, text=True, timeout=20)
    if proc.returncode != 0 or not out_csv.is_file():
        return False, []
    rows: list[list[float]] = []
    for line in out_csv.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            try:
                rows.append([float(x) for x in parts])
            except ValueError:
                continue
    return bool(rows), rows


def run_spice_verification(
    template: str,
    params: dict[str, Any],
    *,
    workdir: Path | str = ".",
) -> dict[str, Any]:
    """
    Templates:
      1. "rc_lowpass_ac":
         params: r_ohm, c_farad, max_enbw_hz?, probe_freq_hz?, min_attenuation_db?
      2. "rail_load_step":
         params: v_init_v, r_source_ohm, c_bulk_uf, esr_ohm, i_base_a, i_step_a, step_us, min_allowed_v
      3. "inrush_softstart":
         params: vin_v, r_path_ohm, c_load_uf, rise_time_us, max_inrush_a
    """
    root = Path(workdir).resolve()
    sim_dir = root / ".edgewright" / "sim"
    sim_dir.mkdir(parents=True, exist_ok=True)
    kind = template.strip().lower()

    if kind == "rc_lowpass_ac":
        r_ohm = float(params["r_ohm"])
        c_farad = float(params["c_farad"])
        if r_ohm <= 0 or c_farad <= 0:
            raise ValueError("r_ohm and c_farad must be positive")
        out_dat = sim_dir / "rc_ac.dat"
        netlist = (
            "* EdgeWright RC Low-Pass AC Testbench\n"
            "VIN in 0 AC 1\n"
            f"R1 in out {r_ohm}\n"
            f"C1 out 0 {c_farad}\n"
            ".control\n"
            "ac dec 30 1 10Meg\n"
            f"wrdata {out_dat} vm(out)\n"
            "quit\n"
            ".endc\n"
            ".end\n"
        )
        used_ngspice, rows = _run_ngspice_netlist(netlist, out_dat, root)
        if used_ngspice:
            curve = [{"freq_hz": r[0], "gain_db": round(20.0 * math.log10(max(1e-12, r[1])), 3), "mag": r[1]} for r in rows]
            # Numerical ENBW trapezoidal integration of |H(f)|^2 df
            enbw = 0.0
            f_3db = 1.0 / (2.0 * math.pi * r_ohm * c_farad)
            for a, b in zip(rows, rows[1:]):
                df = b[0] - a[0]
                enbw += 0.5 * (a[1] ** 2 + b[1] ** 2) * df
                if a[1] >= (1.0 / math.sqrt(2.0)) >= b[1]:
                    f_3db = a[0] + (b[0] - a[0]) * ((1.0 / math.sqrt(2.0) - a[1]) / (b[1] - a[1]))
            engine = "ngspice"
        else:
            f_3db = 1.0 / (2.0 * math.pi * r_ohm * c_farad)
            enbw = 1.0 / (4.0 * r_ohm * c_farad)
            curve = []
            for idx in range(41):
                freq = 10.0 ** (0.15 * idx)
                mag = 1.0 / math.sqrt(1.0 + (2.0 * math.pi * freq * r_ohm * c_farad) ** 2)
                curve.append({"freq_hz": round(freq, 2), "gain_db": round(20.0 * math.log10(mag), 3), "mag": round(mag, 6)})
            engine = "analytical_ac_transfer (ngspice not installed)"

        checks: list[dict[str, Any]] = []
        passed = True
        if "max_enbw_hz" in params:
            lim = float(params["max_enbw_hz"])
            ok = enbw <= lim + 1e-9
            passed = passed and ok
            checks.append({"metric": "enbw_hz", "value": round(enbw, 3), "limit": lim, "passed": ok})
        if "probe_freq_hz" in params and "min_attenuation_db" in params:
            pf = float(params["probe_freq_hz"])
            min_att = float(params["min_attenuation_db"])
            att_db = 10.0 * math.log10(1.0 + (2.0 * math.pi * pf * r_ohm * c_farad) ** 2)
            ok = att_db >= min_att - 1e-9
            passed = passed and ok
            checks.append({"metric": f"attenuation_at_{pf:g}Hz_db", "value": round(att_db, 3), "limit": min_att, "passed": ok})

        return {
            "template": kind,
            "engine": engine,
            "status": "pass" if passed else "fail",
            "metrics": {"f_3db_hz": round(f_3db, 3), "enbw_hz": round(enbw, 3)},
            "checks": checks,
            "waveform": curve[::2] if len(curve) > 45 else curve,
            "summary": f"f_-3dB = {f_3db:.2f} Hz，等效噪声带宽 ENBW = {enbw:.2f} Hz",
        }

    if kind == "rail_load_step":
        v_src = float(params["v_init_v"])
        r_src = float(params["r_source_ohm"])
        c_uf = float(params["c_bulk_uf"])
        esr = float(params.get("esr_ohm", 0.03))
        i_base = float(params.get("i_base_a", 0.002))
        i_step = float(params["i_step_a"])
        step_us = float(params.get("step_us", 200.0))
        min_v = float(params["min_allowed_v"])

        c_f = c_uf * 1e-6
        out_dat = sim_dir / "load_step.dat"
        t_end_us = max(step_us * 2.0, 50.0)
        netlist = (
            "* EdgeWright Rail Load-Step Transient Testbench\n"
            f"VSRC vbat 0 DC {v_src}\n"
            f"RSRC vbat rail {r_src}\n"
            f"RESR rail cap_mid {max(1e-4, esr)}\n"
            f"CBULK cap_mid 0 {c_f} IC={v_src - i_base * r_src}\n"
            f"ILOAD rail 0 PULSE({i_base} {i_base + i_step} 10u 1u 1u {step_us}u {t_end_us * 2}u)\n"
            ".control\n"
            f"tran 1u {t_end_us}u UIC\n"
            f"wrdata {out_dat} v(rail)\n"
            "quit\n"
            ".endc\n"
            ".end\n"
        )
        used_ngspice, rows = _run_ngspice_netlist(netlist, out_dat, root)
        if used_ngspice:
            v_min = min(r[1] for r in rows)
            stride = max(1, len(rows) // 40)
            waveform = [{"t_us": round(r[0] * 1e6, 2), "v_rail": round(r[1], 5)} for r in rows[::stride]]
            engine = "ngspice"
        else:
            # Exact time-stepping ODE solver for RC source + ESR capacitor bank under pulsed load
            dt = (t_end_us * 1e-6) / 400.0
            vc = v_src - i_base * r_src
            v_min = vc
            waveform = []
            for step in range(401):
                t_s = step * dt
                t_u = t_s * 1e6
                iload = (i_base + i_step) if (10.0 <= t_u <= 10.0 + step_us) else i_base
                # Node equation at `rail`: (v_rail - v_src)/r_src + (v_rail - vc)/esr + iload = 0
                if esr > 1e-9:
                    g_src = 1.0 / r_src
                    g_esr = 1.0 / esr
                    v_rail = (v_src * g_src + vc * g_esr - iload) / (g_src + g_esr)
                    ic = (v_rail - vc) * g_esr
                else:
                    v_rail = vc
                    ic = (v_src - vc) / r_src - iload
                v_min = min(v_min, v_rail)
                if step % 10 == 0:
                    waveform.append({"t_us": round(t_u, 2), "v_rail": round(v_rail, 5)})
                vc += (ic / c_f) * dt
            engine = "analytical_ode_transient (ngspice not installed)"

        droop_mv = (v_src - i_base * r_src - v_min) * 1000.0
        ok = v_min >= min_v - 1e-9
        return {
            "template": kind,
            "engine": engine,
            "status": "pass" if ok else "fail",
            "metrics": {"v_min_v": round(v_min, 5), "droop_mv": round(droop_mv, 2)},
            "checks": [{"metric": "v_rail_min_v", "value": round(v_min, 5), "limit": min_v, "margin": round(v_min - min_v, 5), "passed": ok}],
            "waveform": waveform,
            "summary": f"负载阶跃最低轨电压 {v_min:.4f} V (跌落 {droop_mv:.1f} mV)，门限 >= {min_v:.4f} V",
        }

    if kind == "inrush_softstart":
        vin = float(params["vin_v"])
        r_path = float(params["r_path_ohm"])
        c_uf = float(params["c_load_uf"])
        t_rise_us = max(1.0, float(params["rise_time_us"]))
        max_i = float(params["max_inrush_a"])

        c_f = c_uf * 1e-6
        t_end_s = max(t_rise_us * 3.0, 100.0) * 1e-6
        dt = t_end_s / 300.0
        vc = 0.0
        i_peak = 0.0
        waveform = []
        for step in range(301):
            t_s = step * dt
            ramp_v = vin * min(1.0, t_s / (t_rise_us * 1e-6))
            i_now = (ramp_v - vc) / max(1e-4, r_path)
            i_peak = max(i_peak, i_now)
            if step % 10 == 0:
                waveform.append({"t_us": round(t_s * 1e6, 2), "i_inrush_a": round(i_now, 4), "v_out": round(vc, 4)})
            vc += (i_now / c_f) * dt

        ok = i_peak <= max_i + 1e-9
        return {
            "template": kind,
            "engine": "analytical_ode_transient",
            "status": "pass" if ok else "fail",
            "metrics": {"i_inrush_peak_a": round(i_peak, 4)},
            "checks": [{"metric": "i_inrush_peak_a", "value": round(i_peak, 4), "limit": max_i, "margin": round(max_i - i_peak, 4), "passed": ok}],
            "waveform": waveform,
            "summary": f"上电浪涌峰值电流 {i_peak:.3f} A vs 允许上限 {max_i:.3f} A",
        }

    raise ValueError(f"Unsupported simulation template {template!r}")
