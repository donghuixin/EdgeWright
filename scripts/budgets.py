"""First-order, unit-explicit budgets for one hardware operating scenario."""

import math

BOLTZMANN = 1.380649e-23
LIGHT_SPEED = 299792458


def fields(obj, path, required, optional=""):
    if not isinstance(obj, dict):
        raise ValueError(f"{path}: expected an object")
    missing = set(required.split()) - obj.keys()
    unknown = obj.keys() - set((required + " " + optional).split())
    if missing:
        raise ValueError(f"{path}: missing {sorted(missing)}")
    if unknown:
        raise ValueError(f"{path}: unexpected {sorted(unknown)}")


def named_items(obj, path):
    if not isinstance(obj, dict) or not obj:
        raise ValueError(f"{path}: expected at least one named item")
    for name, value in obj.items():
        if not name.strip() or "." in name:
            raise ValueError(f"{path}: invalid name {name!r}")
        yield name, value


def number(obj, key, path, *, minimum=None, positive=False):
    value = obj[key]
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f"{path}.{key}: expected a finite number")
    if positive and value <= 0:
        raise ValueError(f"{path}.{key}: must be positive")
    if minimum is not None and value < minimum:
        raise ValueError(f"{path}.{key}: must be >= {minimum}")
    return value


def check(value, limit, unit, direction="min"):
    margin = value - limit if direction == "min" else limit - value
    if not math.isfinite(margin):
        raise ValueError("non-finite margin: check input magnitudes")
    # Treat floating point roundoff at a limit as equality.
    if math.isclose(value, limit, rel_tol=1e-12, abs_tol=1e-12):
        margin = 0.0
    return dict(value=value, limit=limit, unit=unit, direction=direction,
                margin=margin, passed=margin >= 0)


def power(cfg, radio):
    fields(cfg, "power", "usable_mah nominal_v eol_v series_ohm min_input_v min_life_h states")
    capacity = number(cfg, "usable_mah", "power", positive=True)
    nominal = number(cfg, "nominal_v", "power", positive=True)
    eol = number(cfg, "eol_v", "power", positive=True)
    resistance = number(cfg, "series_ohm", "power", minimum=0)
    hours = number(cfg, "min_life_h", "power", positive=True)
    minimum_v = number(cfg, "min_input_v", "power", positive=True)
    period = 0.0
    peak = 0.0
    charge = {}
    for name, state in named_items(cfg["states"], "power.states"):
        path = f"power.states.{name}"
        fields(state, path, "duration_ms other_ma tx", "other_peak_ma")
        duration = number(state, "duration_ms", path, positive=True)
        current = number(state, "other_ma", path, minimum=0)
        other_peak = current
        if "other_peak_ma" in state:
            other_peak = number(state, "other_peak_ma", path, minimum=current)
        if type(state["tx"]) is not bool:
            raise ValueError(f"{path}.tx: expected true or false")
        if state["tx"] and "tx_ma" not in radio:
            raise ValueError(f"{path}: TX state requires radio.tx_ma")
        tx = radio["tx_ma"] if state["tx"] else 0
        period += duration
        charge[name] = duration * (current + tx)
        peak = max(peak, other_peak + tx)
    avg = math.fsum(charge.values()) / period
    if avg <= 0:
        raise ValueError("power: cycle has no battery consumption")
    droop = peak * resistance / 1000
    metrics = dict(period_ms=period, average_ma=avg, average_mw=avg * nominal,
                   allowed_ma=capacity / hours, peak_ma=peak, droop_v=droop,
                   required_usable_mah=hours * avg,
                   required_eol_v=minimum_v + droop)
    for name, amount in charge.items():
        metrics[f"average_ma.{name}"] = amount / period
    return metrics, {
        "life": check(capacity / avg, hours, "h"),
        "peak_input": check(eol - droop, minimum_v, "V"),
    }


def link(cfg, radio):
    fields(cfg, "link", "frequency_mhz distance_m tx_gain_dbi rx_gain_dbi "
           "extra_loss_db sensitivity_dbm min_margin_db")
    if "tx_dbm" not in radio:
        raise ValueError("link requires radio.tx_dbm")
    freq = number(cfg, "frequency_mhz", "link", positive=True)
    distance = number(cfg, "distance_m", "link", positive=True)
    tx_gain = number(cfg, "tx_gain_dbi", "link")
    rx_gain = number(cfg, "rx_gain_dbi", "link")
    losses = number(cfg, "extra_loss_db", "link", minimum=0)
    sensitivity = number(cfg, "sensitivity_dbm", "link")
    target = number(cfg, "min_margin_db", "link", minimum=0)
    fspl = 20 * math.log10(4 * math.pi * distance * freq * 1e6 / LIGHT_SPEED)
    if fspl < 0:
        raise ValueError("link: distance too short for free-space model")
    received = radio["tx_dbm"] + tx_gain + rx_gain - fspl - losses
    required_tx = sensitivity + target + fspl + losses - tx_gain - rx_gain
    return dict(fspl_db=fspl, received_dbm=received, required_tx_dbm=required_tx), {
        "margin": check(received - sensitivity, target, "dB"),
    }


def analog(cfg, path):
    fields(cfg, path, "temperature_c source_ohm voltage_nv_sqrt_hz current_pa_sqrt_hz "
           "enbw_hz gain signal_uv_rms max_noise_uv_rms min_snr_db",
           "adc_noise_uv_rms adc_span_v adc_bits")
    temperature = number(cfg, "temperature_c", path, minimum=-273.15) + 273.15
    resistance = number(cfg, "source_ohm", path, minimum=0)
    en = number(cfg, "voltage_nv_sqrt_hz", path, minimum=0)
    inoise = number(cfg, "current_pa_sqrt_hz", path, minimum=0)
    bandwidth = number(cfg, "enbw_hz", path, positive=True)
    gain = number(cfg, "gain", path, positive=True)
    signal = number(cfg, "signal_uv_rms", path, positive=True)
    max_noise = number(cfg, "max_noise_uv_rms", path, positive=True)
    min_snr = number(cfg, "min_snr_db", path)
    if "adc_noise_uv_rms" in cfg:
        if "adc_bits" in cfg or "adc_span_v" in cfg:
            raise ValueError(f"{path}: choose either measured ADC noise or ideal quantization")
        adc = number(cfg, "adc_noise_uv_rms", path, minimum=0)
    else:
        if "adc_span_v" not in cfg or "adc_bits" not in cfg:
            raise ValueError(f"{path}: supply adc_noise_uv_rms or adc_span_v and adc_bits")
        span = number(cfg, "adc_span_v", path, positive=True)
        bits = cfg["adc_bits"]
        if type(bits) is not int or not 1 <= bits <= 64:
            raise ValueError(f"{path}.adc_bits: expected an integer from 1 to 64")
        adc = span * 1e6 / (2 ** bits * math.sqrt(12))
    # All contributions in microvolts RMS, referred to the sensor input.
    terms = dict(
        thermal_uv=math.sqrt(4 * BOLTZMANN * temperature * resistance * bandwidth) * 1e6,
        voltage_uv=en * math.sqrt(bandwidth) * 1e-3,
        current_uv=inoise * resistance * math.sqrt(bandwidth) * 1e-6,
        adc_uv=adc / gain,
    )
    noise = math.hypot(*terms.values())
    if noise == 0:
        raise ValueError(f"{path}: zero total noise, SNR undefined")
    snr = 20 * math.log10(signal / noise)
    return terms, {
        "noise": check(noise, max_noise, "µV RMS", "max"),
        "snr": check(snr, min_snr, "dB"),
    }


def mechanical(cfg, path):
    if not isinstance(cfg, dict):
        raise ValueError(f"{path}: expected a mechanical check")
    kind = cfg.get("kind")
    if kind == "clearance":
        fields(cfg, path, "kind available_mm stack_mm tolerance_mm min_gap_mm")
        available = number(cfg, "available_mm", path, positive=True)
        stack = cfg["stack_mm"]
        if not isinstance(stack, list) or not stack:
            raise ValueError(f"{path}.stack_mm: expected a non-empty list")
        for index in range(len(stack)):
            number(stack, index, path + ".stack_mm", minimum=0)
        gap = available - math.fsum(stack)
        limit = number(cfg, "min_gap_mm", path, minimum=0)
    elif kind == "opening":
        fields(cfg, path, "kind opening_mm part_mm offset_mm tolerance_mm min_gap_mm")
        opening = number(cfg, "opening_mm", path, positive=True)
        part = number(cfg, "part_mm", path, positive=True)
        offset = number(cfg, "offset_mm", path)
        gap = (opening - part) / 2 - abs(offset)
        limit = number(cfg, "min_gap_mm", path, minimum=0)
    elif kind == "bend":
        fields(cfg, path, "kind arc_mm angle_deg tolerance_mm min_radius_mm")
        arc = number(cfg, "arc_mm", path, positive=True)
        angle = number(cfg, "angle_deg", path, positive=True)
        gap = arc / math.radians(angle)
        limit = number(cfg, "min_radius_mm", path, positive=True)
    else:
        raise ValueError(f"{path}.kind: expected clearance, opening or bend")
    tolerance = number(cfg, "tolerance_mm", path, minimum=0)
    return {"nominal_mm": gap}, {kind: check(gap - tolerance, limit, "mm")}


def compute(design):
    fields(design, "design", "revision", "radio power link analog mechanical sources")
    if not isinstance(design["revision"], str) or not design["revision"].strip():
        raise ValueError("revision: expected a non-empty string")
    if "sources" in design:
        for name, source in named_items(design["sources"], "sources"):
            if not isinstance(source, str) or not source.strip():
                raise ValueError(f"sources.{name}: expected a reference")
    radio = design.get("radio", {})
    if "radio" in design:
        fields(radio, "radio", "", "tx_dbm tx_ma")
        if "tx_dbm" in radio:
            number(radio, "tx_dbm", "radio")
        if "tx_ma" in radio:
            number(radio, "tx_ma", "radio", positive=True)
    metrics, checks = {}, {}

    def collect(prefix, results):
        values, tests = results
        for name, value in values.items():
            if not math.isfinite(value):
                raise ValueError(f"{prefix}.{name}: non-finite result")
            metrics[f"{prefix}.{name}"] = value
        for name, test in tests.items():
            checks[f"{prefix}.{name}"] = test

    for domain, calculate in (("power", power), ("link", link)):
        if domain in design:
            collect(domain, calculate(design[domain], radio))
    for domain, calculate in (("analog", analog), ("mechanical", mechanical)):
        if domain in design:
            for name, item in named_items(design[domain], domain):
                path = f"{domain}.{name}"
                collect(path, calculate(item, path))
    if not checks:
        raise ValueError("provide at least one design domain")
    return metrics, checks
