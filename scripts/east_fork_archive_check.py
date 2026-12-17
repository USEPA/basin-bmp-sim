"""Check frozen East Fork Cost 06a endpoints against the 06b and 06c reports."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
import pandas as pd

from basin_bmp_sim.common.money import cents_usd, placement_cents
from basin_bmp_sim.outputs.streaming import iter_retained_evaluations, iter_retained_inventories
from scripts.east_fork_cost_accounting import physical_record
from scripts.east_fork_cost_checks import check_accounts


# These exact historical deliveries are a fixed regression fixture.
ARCHIVES = {
    "east_fork_cost_06a_results.zip": "5f3c478b3e30ed119bfce63facab0b2046376a0523bdf3427b8bef310fb9b5d3",
    "east_fork_cost_06b_results.zip": "7b08f1c97d61ee9a04bbe55df54ae8801f1ca23be6bbfdd5e31b5c65c9726057",
    "east_fork_cost_06c_results.zip": "7b2bdf60e3b3fa6b16c5832971d7d4dbc4d220fcef8dad2dc1a877787def8d61",
}
RUN_FILES = ("run_manifest.json", "strategy.yaml", "evaluation.yaml", "resolved_strategy.yaml",
             "summary.json", "stream.sqlite")
KEY = ["price_case", "case", "pollutant", "rule", "limit", "cps"]


def _bookings(folder, rates, plans):
    """Check each price against the actual fields of the evaluated first-case inventory.

    Parameters
    ----------
    folder : pathlib.Path
        Temporary copy of a single archived run.
    rates : dict
        Price schedules in the Cost 06a manifest.
    plans : dict
        Re-enrolled accounts by inventory ID, including unchanged treatments.
    """
    for inv in iter_retained_inventories(folder):
        rows = plans[inv["realization_id"]]
        physical = json.dumps(physical_record(inv), sort_keys=True, separators=(",", ":"))
        digest = sha256(physical.encode()).hexdigest()
        for row in rows:
            rate = rates[row.price_case]["pricing"]["rates"][str(row.cps)]["public_usd_ha"]
            cents = sum(placement_cents([(rate, p["design"]["cost_quantity_ha"])]) for p in inv["placements"])
            if row.physical_sha256 != digest or row.public_usd != cents_usd(cents):
                raise ValueError("Archived plan differs from the evaluated treatment or payment")


def _endpoints(archive, folder):
    """Use the framework's completed-stream readers on the saved 06a runs.

    Parameters
    ----------
    archive : zipfile.ZipFile
        Original Cost 06a results.
    folder : pathlib.Path
        Temporary storage for one run at a time.

    Returns
    -------
    pandas.DataFrame
        Signed outlet reductions and schedule-specific payments for re-enrolled plans.
    """
    meta = json.loads(archive.read("review/manifest.json"))
    accounts = pd.read_csv(BytesIO(archive.read("review/accounting.csv")), float_precision="round_trip")
    check_accounts(accounts, meta["design"], meta["cases"])
    enrolled = accounts[accounts.experiment == "reenroll"]
    plans = {}
    for row in enrolled.itertuples(index=False):
        key = row.evaluation_source, row.block, row.rule, row.limit, row.cps
        plans.setdefault(key, {}).setdefault(row.inventory, []).append(row)

    rows = []
    for name in archive.namelist():
        if not name.endswith("/stream.sqlite"):
            continue
        root = name.removesuffix("stream.sqlite")
        _, source, block, case, _, strategy, _ = root.split("/")
        rule, limit, code = strategy.split("_")
        group = plans[source, int(block.removeprefix("block_")), rule, limit, int(code)]
        for file in RUN_FILES:
            (folder / file).write_bytes(archive.read(root + file))
        if case == "clustered":
            _bookings(folder, meta["cases"], group)
        for record in iter_retained_evaluations(folder):
            for plan in group[record["realization_id"]]:
                if record["inventory_sha256"] != plan.evaluated_inventory_sha256:
                    raise ValueError("Annual result belongs to another physical inventory")
                for pollutant in ("TN", "TP", "TSS"):
                    pair = record["values"][pollutant + "_export"]["1"]
                    if abs(pair["baseline"] - pair["scenario"] + pair["change"]) > 1e-7:
                        raise ValueError("Annual outlet pair does not reconcile")
                    rows.append((plan.price_case, case, pollutant, rule, limit, plan.cps, plan.block,
                                 plan.inventory, record["parameter_set_id"], record["replicate_id"],
                                 plan.public_usd, -pair["change"]))
    data = pd.DataFrame(rows, columns=[*KEY, "block", "inventory", "parameter", "replicate", "usd", "kg"])
    if (len(data) != 864 * 128 or data.duplicated(KEY + ["block", "inventory", "parameter", "replicate"]).any()
            or not data.groupby(KEY + ["block", "inventory"]).size().eq(8).all()):
        raise ValueError("Incomplete Cost 06a evaluation grid")
    return data


def _estimates(data):
    """Independently reconstruct the historical estimates, retaining adverse draws.

    Parameters
    ----------
    data : pandas.DataFrame
        Paired re-enrollment results with one payment per plan.

    Returns
    -------
    tuple
        Primary TP comparisons and public cost estimates indexed by program.
    """
    plans = data.groupby([*KEY, "block", "inventory"]).agg(usd=("usd", "first"), kg=("kg", "mean"))
    blocks = plans.groupby([*KEY, "block"]).mean()
    mean = blocks.groupby(KEY).mean()
    ratios = (mean.usd / mean.kg.where(mean.kg > 1e-9)).rename("public_usd_kg").to_frame()
    primary = blocks.xs(("susceptible", "TP", "budget"), level=["case", "pollutant", "limit"])
    paired = primary.kg.unstack("cps")
    gaps = (paired[590] - paired[329]).groupby(["price_case", "rule"]).agg(mean_kg_yr="mean", mcse_kg_yr="sem")
    return gaps, ratios


def _compare(estimates, reference, size):
    """Require every frozen comparison key and a tight absolute agreement.

    Parameters
    ----------
    estimates, reference : pandas.DataFrame
        Indexed estimates and the archived table for the same endpoint.
    size : int
        Expected number of distinct comparisons.

    Returns
    -------
    pandas.DataFrame
        Both values and their signed differences on the original scale.
    """
    expected = reference.set_index(estimates.index.names, verify_integrity=True)[estimates.columns]
    if len(estimates) != size or not estimates.index.equals(expected.sort_index().index):
        raise ValueError("Unexpected historical comparison grid")
    delta = estimates - expected
    if not np.isfinite(delta).all().all() or delta.abs().gt(1e-9).any().any():
        raise ValueError("Historical endpoint differs from the frozen reference")
    return estimates.join(expected.add_prefix("archived_")).join(delta.add_prefix("difference_"))


def run(archives, output):
    """Verify the archived study without executing a simulation or changing the ZIPs.

    Parameters
    ----------
    archives : pathlib.Path
        Directory containing the three original Cost 06 ZIPs.
    output : pathlib.Path
        Fresh directory for the two checks and their provenance.
    """
    if output.exists():
        raise FileExistsError(output)
    for name, digest in ARCHIVES.items():
        with (archives / name).open("rb") as stream:
            checksum = sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(chunk)
        if checksum.hexdigest() != digest:
            raise ValueError(f"Unexpected frozen archive {name}")
    source, precision, report = [archives / name for name in ARCHIVES]
    with TemporaryDirectory() as temp, ZipFile(source) as original:
        gaps, ratios = _estimates(_endpoints(original, Path(temp)))
    with ZipFile(precision) as archive:
        reference = pd.read_csv(BytesIO(archive.read("review/primary_tp.csv")), float_precision="round_trip")
        gaps = _compare(gaps, reference, 9)
    with ZipFile(report) as archive:
        reference = pd.read_csv(BytesIO(archive.read("review/cost_effectiveness.csv")), float_precision="round_trip")
        ratios = _compare(ratios, reference, 864)
    output.mkdir(parents=True)
    gaps.to_csv(output / "primary_tp.csv")
    ratios.to_csv(output / "public_cost_ratios.csv")
    checks = "".join(f"{digest}  {name}\n" for name, digest in ARCHIVES.items())
    (output / "archive_sha256.txt").write_text(checks, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="fresh verification directory")
    parser.add_argument("--archives", required=True, type=Path, help="directory containing Cost 06a, b and c ZIPs")
    options = parser.parse_args()
    run(options.archives, options.output)
    print("Verified 9 historical TP differences, their paired errors and 864 public cost ratios.")
