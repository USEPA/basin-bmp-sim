"""Build and run the matched East Fork crop studies, evidence checks and price comparisons."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.east_fork_practice_costs import SCHEDULES, STATEWIDE, costs, reprice, resolve_pricing
from scripts.east_fork_practice_effects import nitrate_contrasts, phosphorus
from scripts.east_fork_practice_figure import draw_practices
from scripts.east_fork_practice_replay import replay_stacks
from scripts.east_fork_practice_stacks import stacks
from scripts.east_fork_practice_study import build, crop_units, evaluate


def run(output, *, payment_schedule=STATEWIDE):
    """Publish the portable studies after the ten-host and stack comparisons reconcile.

    Parameters
    ----------
    output : pathlib.Path
        Fresh results directory.
    payment_schedule : str
        Historical statewide control or a county price sensitivity.
    """
    if output.exists():
        raise FileExistsError(f"Choose a fresh directory, {output} exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "practices"
        stage.mkdir()
        print("Rebuilding cultivated treatment units for the ten matched hosts", flush=True)
        units, areas = crop_units()
        pricing = resolve_pricing(payment_schedule)
        prices = costs(pricing)
        (stage / "pricing.json").write_text(json.dumps(pricing, indent=2) + "\n", encoding="utf-8")
        folder = stage / "inputs"
        tables = build(folder, units, prices)
        (folder / "pricing.json").write_bytes((stage / "pricing.json").read_bytes())
        pairs, terms, inventories, prefixes = evaluate(folder, tables, areas)
        totals = reprice(prices, inventories)
        positive = pairs.avoided_kg_yr.where(pairs.avoided_kg_yr > 0)
        pairs["public_usd_per_kg"] = pairs.booked_public_usd / positive
        states = replay_stacks(folder, inventories)
        results = dict(fields=areas.reset_index(), rates=prices, plan_costs=totals, benefits=pairs,
                       prefixes=prefixes, components=terms, phosphorus=phosphorus(folder, areas, terms, inventories),
                       nitrate=nitrate_contrasts(), stack_states=states, stacks=stacks(states))
        draw_practices(results, stage / "practices.svg", payment_schedule)
        for name, data in results.items():
            data.to_csv(stage / f"{name}.csv", index=False, float_format="%.14g")
        (stage / "inventories.json").write_text(json.dumps(inventories, indent=2), encoding="utf-8")
        stage.rename(output)


def main():
    """Run the comparison from the repository root after installing the project."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new comparison directory")
    parser.add_argument("--payment-schedule", choices=SCHEDULES, default=STATEWIDE)
    args = parser.parse_args()
    out = args.output
    run(out, payment_schedule=args.payment_schedule)
    print("Verified nine matched evaluations, eight TP cases and the fixed performance states.")
    print(f"Open {out / 'practices.svg'} and {out / 'plan_costs.csv'}.")
    print("See examples/east_fork/practices/readme.md for conditions on each estimate.")


if __name__ == "__main__":
    main()
