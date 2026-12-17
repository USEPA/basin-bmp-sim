"""Load complete East Fork program results for a paired precision analysis."""

from dataclasses import asdict
import json
from pathlib import Path

from scripts import east_fork_cost_comparison as costs
from scripts.east_fork_decision_inputs import CASES
from scripts.east_fork_pilot_plans import TARGETS, Design
from scripts.east_fork_programs import check_program_tables, program_cases, read_program_tables
from scripts.east_fork_review import _digest
from scripts.east_fork_stability import CELL


def _tables(root):
    """Verify the small companion archive and infer its retained grid.

    Parameters
    ----------
    root : pathlib.Path
        Extracted tables archive with checksums, rates and review files.

    Returns
    -------
    tuple
        Observable design metadata, accounts and distinct annual records.
    """
    checks = root / "SHA256SUMS.txt"
    required = {"rates.json", "review/accounting.csv", "review/annual.csv.gz",
                "review/programs.csv", "review/program_blocks.csv"}
    seen = set()
    for line in checks.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        path = root / name
        if (not name or name in seen or not path.resolve().is_relative_to(root)
                or not path.is_file() or _digest(path) != digest):
            raise ValueError(f"Invalid file or checksum in the program tables archive for {name}")
        seen.add(name)
    if not required.issubset(seen):
        raise ValueError("Incomplete checksums for program tables and rates")
    folder = root / "review"
    ledger, annual = read_program_tables(folder)
    matched = ledger.limit.eq("matched")
    if (annual.empty or not ledger.budget_usd.isna().equals(matched)
            or not ledger.area_limit_acres.isna().equals(~matched)):
        raise ValueError("Expected annual outcomes and distinct funding and area limits")
    blocks, inventories, landscapes, parameters, replicates = map(int, annual[CELL].nunique())
    design = Design(inventories=inventories, landscapes=landscapes, parameters=parameters, replicates=replicates,
                    public_budget_usd=float(ledger.budget_usd.dropna().unique().item()),
                    area_limit_acres=float(ledger.area_limit_acres.dropna().unique().item()))
    cases = program_cases(design.public_budget_usd)
    if json.loads((root / "rates.json").read_text(encoding="utf-8")) != cases:
        raise ValueError("Unexpected program prices or public limit")
    check_program_tables(folder, ledger, annual, design, blocks, cases)
    # Only the observed draw identities survive in this export. Never report
    # the Design constructor's default seed as the original root.
    meta = dict(blocks=blocks, design=dict(asdict(design), seed=None), cases=cases, source_seed_policy=None,
                source_kind="tables", source_sha256=_digest(checks))
    return meta, ledger, annual


def load_programs(source):
    """Verify a completed 24-program comparison before using its independent blocks.

    Parameters
    ----------
    source : pathlib.Path
        Full review folder or the root of the extracted tables archive.

    Returns
    -------
    tuple
        Run metadata, plan accounts and distinct annual observations. The root
        seed and its generation policy are unknown for the tables archive.
    """
    root = Path(source).resolve()
    if not (root / "manifest.json").is_file() and (root / "review/manifest.json").is_file():
        root = root / "review"
    manifest = root / "manifest.json"
    if manifest.is_file():
        meta = json.loads(manifest.read_text(encoding="utf-8"))
        if (meta.get("cost_format") != 3 or meta.get("experiment") != "all_programs"
                or meta.get("plans_only") is not False):
            raise ValueError("Use a completed --all-programs comparison with annual results")
        ledger, annual = costs.verify(root)
        meta.update(source_kind="review", source_sha256=_digest(manifest))
    elif (root / "SHA256SUMS.txt").is_file():
        meta, ledger, annual = _tables(root)
    else:
        raise ValueError("Supply the full program review or the root of its extracted tables archive")

    # The per-price checks validate the rows matched to each plan. Also
    # reject stray observations which would inflate the reported workload.
    design = meta["design"]
    distinct = ledger.loc[ledger.experiment.eq("reenroll"), costs.PHYSICAL].drop_duplicates()
    per_plan = design["landscapes"] * design["parameters"] * design["replicates"] * len(CASES) * len(TARGETS)
    if len(annual) != len(distinct) * per_plan:
        raise ValueError("Unexpected number of annual results for distinct physical plans")
    return meta, ledger, annual
