"""Build matched annual studies from the existing Fivemile pilot definitions."""

from dataclasses import replace
from pathlib import Path
import shutil

import yaml

from basin_bmp_sim.common.random_streams import scoped_seed
from basin_bmp_sim.config.replications import replication_seeds


CASES = ("stochastic", "combined", "clustered", "susceptible")
SEED_POLICY = "framework-evaluation-root-v1"


def block_design(design, block):
    """Preserve the pilot as block one and redraw every axis for later blocks.

    Parameters
    ----------
    design : Design
        Pilot dimensions and root seed.
    block : int
        One-based independent repeat number.

    Returns
    -------
    Design
        A new root for offers, prior use, landscapes, response and implementation.
    """
    if type(block) is not int or block < 1:
        raise ValueError("Expected a positive block number")
    # Fivemile needs a fresh set of offers before publishing inventory_source.
    # The pilot uses one root for its distinct physical and scientific streams.
    roots = replication_seeds({"evaluation_base_seed": design.seed}, {},
                              {"count": block, "redraw_crossed_seed": None}, block)
    return replace(design, seed=roots["evaluation_base_seed"])


def saved_block_design(design, block, manifest):
    """Recover a saved cohort without assigning new random streams to old data.

    Parameters
    ----------
    design : Design
        Root design from a verified review.
    block : int
        One-based block within the saved run.
    manifest : dict
        Source metadata. Reviews predating framework replication had no seed tag.

    Returns
    -------
    Design
        Physical and scientific settings to check against the recorded cohort.
    """
    if "seed_policy" not in manifest:
        # Read-only replay of the original decision reviews.
        seed = design.seed if block == 1 else scoped_seed(design.seed, "ensemble", "east_fork_decisions", block)
        return replace(design, seed=seed)
    if manifest["seed_policy"] != SEED_POLICY:
        raise ValueError("Unknown decision seed policy")
    return block_design(design, block)


def _read(path):
    """Load an existing pilot configuration.

    Parameters
    ----------
    path : pathlib.Path
        YAML specification.

    Returns
    -------
    dict
        Decoded settings.
    """
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def prepare_cases(source, folder, *, all_strategies):
    """Copy only the needed inputs and layer one scientific change at a time.

    Parameters
    ----------
    source : pathlib.Path
        Pilot inputs with published physical inventories.
    folder : pathlib.Path
        New self-contained study input directory.
    all_strategies : bool
        Include all enrollment rules and prior-use scenarios.

    Returns
    -------
    list of dict
        Ordered strategies included in every study.
    """
    folder.mkdir()
    study = _read(source / "study_stochastic.yaml")
    selected = [s for s in study["strategies"] if all_strategies or
                s["name"].startswith(("uniform_matched_", "uniform_budget_"))]
    evaluation = _read(source / "evaluation_stochastic.yaml")
    reference = _read(source / "formulation_stochastic.yaml")
    paths = _read(source / "formulation_paths_wide.yaml")
    sharing = _read(source / "formulation_neighborhood.yaml")
    exposure = _read(source / "formulation_susceptible.yaml")
    combined = dict(reference, pathway_uncertainty=paths["pathway_uncertainty"])
    clustered = dict(combined, parcels=sharing["parcels"], load_group_probability=sharing["load_group_probability"])
    models = dict(stochastic=reference, combined=combined, clustered=clustered,
                  susceptible=dict(clustered, bmp_exposure=exposure["bmp_exposure"]))
    # Include the fixed parcel package used to generate the saved inventories.
    files = {"parcels.gpkg", "neighborhoods.csv", clustered["parcels"]}
    files.update(reference[key] for key in ("domain", "outlets", "parcels", "bmp_efficiency"))
    for name in files:
        shutil.copyfile(source / name, folder / name)
    for entry in selected:
        relative = Path(entry["inventory_source"])
        shutil.copytree(source / relative, folder / relative)
    for case, model in models.items():
        inputs = dict(evaluation, input_files=dict(model_config=f"formulation_{case}.yaml"))
        definition = dict(study, evaluation=f"evaluation_{case}.yaml", strategies=selected)
        for kind, cfg in (("formulation", model), ("evaluation", inputs), ("study", definition)):
            (folder / f"{kind}_{case}.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return selected
