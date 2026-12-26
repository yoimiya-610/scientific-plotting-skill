"""Create synthetic research fixtures. Existing files are never replaced."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def write_synthetic(destination):
    folder = Path(destination)
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42071)

    potential = np.r_[np.linspace(-0.25, 0.8, 111), np.linspace(0.8, -0.25, 111)[1:]]
    forward = np.arange(potential.size) <= 110
    cv = []
    for sample, amplitude, shift in [("Sample A", 1.05, 0), ("Sample B", 0.73, 0.05)]:
        current = np.where(
            forward, 0.17 + amplitude * np.exp(-((potential - 0.44 - shift) / 0.135) ** 2),
            -0.16 - 0.81 * amplitude * np.exp(-((potential - 0.16 - shift) / 0.11) ** 2),
        ) + 0.15 * potential
        cv.append(pd.DataFrame({"sample": sample, "cycle": 1, "acquisition_index": np.arange(potential.size),
                                "potential_v": potential, "current_ma": current}))

    frequencies = np.geomspace(50000, 1, 35)
    eis = []
    for sample, resistance, capacitance in [("Sample A", 37, 0.0002), ("Sample B", 53, 0.00013)]:
        omega = 2 * np.pi * frequencies
        impedance = 4.8 + resistance / (1 + 1j * omega * resistance * capacitance) + 1j * omega * 1.8e-6
        eis.append(pd.DataFrame({"sample": sample, "frequency_hz": frequencies,
                                 "z_real_ohm": impedance.real, "z_imag_ohm": impedance.imag}))

    groups = []
    for sample, mean, spread in [("Sample A", 1.3, 0.12), ("Sample B", 1.82, 0.23), ("Sample C", 1.57, 0.19)]:
        groups.append(pd.DataFrame({"sample": sample, "replicate": np.arange(1, 9), "response_ma": rng.normal(mean, spread, size=8)}))

    conditions = [(temperature, concentration) for concentration in (0.2, 0.4, 0.6, 0.8, 1.0)
                  for temperature in (20, 30, 40, 50, 60, 70) if (temperature, concentration) != (70, 0.2)]
    screening = pd.DataFrame(conditions, columns=["temperature_c", "concentration_mol_l"])
    screening["response_ma"] = 1.2 + 2.6 * np.exp(
        -((screening["temperature_c"] - 48) / 19) ** 2 - ((screening["concentration_mol_l"] - 0.66) / 0.31) ** 2
    )

    compositions = np.array([(a, b, 6 - a - b) for a in range(7) for b in range(7 - a)], dtype=float) / 6
    a, b, c = compositions.T
    ternary = pd.DataFrame({"component_a": a, "component_b": b, "component_c": c,
                            "response_ma": 0.9 + 2.8 * a * b + 1.8 * b * c + 0.5 * a})

    shift = np.linspace(200, 850, 261)
    spectra = []
    for index, sample in enumerate(("Sample A", "Sample B", "Sample C")):
        intensity = 0.16 + 0.00015 * (shift - 200) + (0.62 + index * 0.13) * np.exp(-((shift - 395 - index * 9) / 22) ** 2)
        intensity += (0.39 - index * 0.05) * np.exp(-((shift - 647 + index * 5) / 35) ** 2)
        spectra.append(pd.DataFrame({"sample": sample, "shift_cm_inverse": shift, "intensity_au": intensity}))

    tables = {
        "cv": pd.concat(cv, ignore_index=True),
        "eis": pd.concat(eis, ignore_index=True),
        "groups": pd.concat(groups, ignore_index=True),
        "screening": screening, "ternary": ternary, "raman": pd.concat(spectra, ignore_index=True),
    }
    metadata = {
        "data_status": "synthetic",
        "random_seed": 42071,
        "cv": {"potential_reference": "Ag/AgCl", "current_unit": "mA", "scan_rate_mv_s": 50,
               "acquisition_order": "row order within sample and cycle"},
        "eis": {"imaginary_column": "z_imag_ohm", "imaginary_definition": "Im(Z)", "impedance_unit": "Ω"},
        "groups": {"replication": "independent synthetic observations", "response_unit": "mA"},
        "screening": {"response_unit": "mA", "missing_cell": {"temperature_c": 70, "concentration_mol_l": 0.2}},
        "ternary": {"component_basis": "mole fraction", "component_sum": 1},
        "raman": {"shift_unit": "cm⁻¹", "intensity_unit": "a.u."},
    }
    for name, table in tables.items():
        with (folder / f"synthetic_{name}.csv").open("x", encoding="utf-8", newline="") as handle:
            table.to_csv(handle, index=False, lineterminator="\n", float_format="%.12g")
    with (folder / "synthetic_metadata.json").open("x", encoding="utf-8") as handle:
        json.dump(metadata, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", default=Path(__file__).parent / "synthetic")
    write_synthetic(parser.parse_args().destination)
