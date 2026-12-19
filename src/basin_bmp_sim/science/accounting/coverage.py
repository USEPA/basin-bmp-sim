"""Audit annual source overlap, pathway exposure and nested gauge coverage."""
from __future__ import annotations

from dataclasses import dataclass, fields
from hashlib import sha256
from math import isclose
from urllib.parse import quote

import numpy as np

from basin_bmp_sim.common.json_io import canonical_json
from basin_bmp_sim.common.quality import check, check_identity
from basin_bmp_sim.common.validation import fields as validate_fields
from basin_bmp_sim.science.formulations.plet_rusle.parameters import RUSLE_REQUIRED_INPUTS


_COMPONENTS = {
    "background_manure": "Manure exports in background loads and modeled animal operations",
    "background_feedlot": "Direct runoff in background loads and modeled feedlots",
    "runoff_sediment_nutrients": "Sediment nutrients in runoff concentrations and RUSLE",
    "delivery_losses": "The same delivery losses in input loads and downstream routing",
    "efficiency_exposure": "Bypass or susceptibility in efficiencies and explicit exposure rules",
}


def validate_source_provenance(cfg):
    """Validate declarations about effects already embedded in scientific inputs.

    Parameters
    ----------
    cfg : dict
        Annual model settings with optional source_provenance metadata.

    Returns
    -------
    dict
        Component names mapped to included, excluded or unknown.
    """
    metadata = validate_fields(cfg.get("source_provenance", {}), (), _COMPONENTS, "source_provenance")
    for key, value in metadata.items():
        if value not in ("included", "excluded", "unknown"):
            raise ValueError(f"source_provenance.{key} must be included, excluded or unknown")
    return metadata


def _overlap(metadata, component):
    """Flag possible overlap only for mechanisms enabled in this evaluation.

    Parameters
    ----------
    metadata : dict
        Validated input provenance.
    component : str
        Mechanism present in the scientific formulation.
    """
    value = metadata.get(component, "unknown")
    status = "PASS" if value == "excluded" else "WARNING"
    reason = {"included": "possible double counting", "excluded": "excluded by declaration",
              "unknown": "input basis unknown, review for overlap"}[value]
    check(f"source_overlap.{component}", status, f"{_COMPONENTS[component]} — {reason}",
          context={"input_basis": value})


def routing_profile(inputs):
    """Count unrouted parcels, unused outlets and active transfer losses once.

    Parameters
    ----------
    inputs : PreparedAnnualInputs
        Complete prepared parcel routing and delivery declarations.

    Returns
    -------
    tuple or None
        Unrouted parcel count, unused outlet count and whether at least one
        active delivery factor is below one. Partial snapshots used only for
        input sampling can omit routing rows until an evaluation is requested.
    """
    if len(inputs.parcel_ids) != len(inputs.parcel_out_oids):
        return None
    used = set()
    unrouted = 0
    attenuated = False
    factors = []
    if "TSS" in inputs.pollutants:
        factors.extend(("sdr_f_to_s", "sdr_s_to_o"))
    if any(pol != "TSS" for pol in inputs.pollutants):
        factors.extend(("ndr_f_to_s", "ndr_s_to_o"))
    for pid, outlets in zip(inputs.parcel_ids, inputs.parcel_out_oids, strict=True):
        unrouted += int(not outlets)
        used.update(outlets)
        if not attenuated:
            for oid in outlets:
                link = inputs.delivery_coeffs.get((pid, oid), {})
                if any(link.get(key, 1.) < 1. for key in factors):
                    attenuated = True
                    break
    return unrouted, len(set(inputs.outlet_oids) - used), attenuated


@dataclass
class _Exposure:
    """Mass totals for all source contributions within one practice and pathway."""

    eligible: float = 0.
    design: float = 0.
    outside_design: float = 0.
    explicit_design: float = 0.
    implicit_design: float = 0.
    exposed: float = 0.
    bypassed: float = 0.
    unaffected: float = 0.
    removed: float = 0.
    residual: float = 0.


def begin_coverage(ctx):
    """Start bounded coverage accounting without retaining individual records.

    Parameters
    ----------
    ctx : AnnualScientificContext
        New scientific realization with validated parcel and practice inputs.
    """
    ctx.coverage_totals = {}
    ctx.coverage_max_error = 0.
    metadata = validate_source_provenance(ctx.cfg)
    if ctx.inputs.routing_profile is None:
        raise ValueError("Annual evaluation requires a parcel_out_oids row for each parcel")
    unrouted, unused, attenuated = ctx.inputs.routing_profile
    for code, value, label in (("unrouted_parcels", unrouted, "Parcels without an outlet"),
                               ("unused_outlets", unused, "Outlets without contributing parcels")):
        check(f"spatial.{code}", "WARNING" if value else "PASS", label, value=value, unit="count")
    if attenuated:
        _overlap(metadata, "delivery_losses")
    if ctx.inputs.afo_inputs and ctx.inputs.afo_inputs.get("operations"):
        _overlap(metadata, "background_manure")
        _overlap(metadata, "background_feedlot")


def track_exposure(ctx, record, pollutant, rates, effects, matched, area, coverage, after):
    """Reconcile each signed effect against the updated eligible pathway state.

    Parameters
    ----------
    ctx : AnnualScientificContext
        Current evaluation with its own coverage totals.
    record : dict
        Host identity and practice code.
    pollutant : str
        Modeled constituent.
    rates, effects : dict
        Pre-treatment eligible rates and unadjusted post-failure coefficients.
    matched : dict
        Explicit exposure basis and fraction by pathway, excluding net responses.
    area, coverage : float
        Contributing hectares and the physical design fraction.
    after : dict
        Eligible rates read back after application, excluding direct feedlot load.
    """
    for path, rate in rates.items():
        key = record["cps"], pollutant, path
        totals = ctx.coverage_totals.get(key)
        if totals is None:
            totals = ctx.coverage_totals[key] = _Exposure()
        eligible = rate * area
        design = eligible * coverage
        totals.eligible += eligible
        totals.design += design
        totals.outside_design += eligible - design
        if path in matched:
            basis, fraction = matched[path]
            responded = design * fraction
            totals.explicit_design += design
            totals.exposed += responded
            if basis == "contact":
                totals.bypassed += design - responded
            else:
                totals.unaffected += design - responded
        else:
            # Net coefficients tell us the response, not the contacted mass.
            totals.implicit_design += design
            responded = design
        removed = responded * effects[path]
        residual = after[path] * area
        error = abs(eligible - removed - residual)
        if not isclose(eligible - removed, residual, rel_tol=1e-9, abs_tol=1e-8 + 1e-12 * abs(eligible)):
            check("exposure.balance", "ERROR", f"Pathway mass mismatch for {key} at host {record['pid']}",
                  value=error, unit="kg/yr")
        ctx.coverage_max_error = max(ctx.coverage_max_error, error)
        totals.removed += removed
        totals.residual += residual


def _nested_links(inputs, state, plans):
    """Independently derive the links requiring separate pre-wetland state.

    Parameters
    ----------
    inputs : PreparedAnnualInputs
        Full parcel-to-gauge membership.
    state : AnnualResponseState
        Actual source links after the complete placement sequence.
    plans : sequence
        Validated host choices and physical designs.
    """
    expected = set()
    for choice, design in plans:
        if design.family != "wetland":
            continue
        receiving = set(inputs.parcel_out_oids[choice.parcel_index])
        for source, fraction in design.treated:
            if fraction > 0.:
                upstream = set(inputs.parcel_out_oids[source]) - receiving
                expected.update((source, oid) for oid in upstream)
    actual = {(source, oid) for source, links in state.upstream.links.items() for oid in links}
    if actual != expected:
        source, oid = min(expected ^ actual)
        check("spatial.nested_links", "ERROR",
              f"Inconsistent wetland bypass at source {inputs.parcel_ids[source]}, outlet {oid}")
    check("spatial.nested_links", "PASS", "Verified source links above downstream wetlands",
          value=len(expected), unit="links")


def check_background(ctx):
    """Fingerprint realized parcel pathways before any animal sources are added.

    Parameters
    ----------
    ctx : AnnualScientificContext
        Context with the sampled background array for a persistent landscape.
    """
    inputs = ctx.inputs
    axes = [list(map(str, inputs.parcel_ids)), list(inputs.pollutants), list(inputs.pathway_names)]
    digest = sha256(canonical_json(axes).encode("ascii"))
    digest.update(np.ascontiguousarray(ctx.background_pathways, dtype="<f8").tobytes())
    check_identity(f"annual.background.{ctx.landscape_seed}", digest.hexdigest(),
                   "Same landscape seed reproduces the pre-manure parcel and pathway rates.")


def finish_coverage(ctx, model, plans):
    """Report annual exposure totals and verify the final nested outlet topology.

    Parameters
    ----------
    ctx : AnnualScientificContext
        Current evaluation with its coverage totals.
    model : AnnualModelRealization
        Completed scientific state with realized parameters and source links.
    plans : sequence
        Validated ordered host choices and designs.
    """
    _nested_links(ctx.inputs, model.response_state, plans)
    metadata = ctx.cfg.get("source_provenance", {})
    if ctx.inputs.load_generation_mode == "plet_rusle":
        nutrients = [k for pol, k in (("TN", "sediment_n_pct"), ("TP", "sediment_p_pct"))
                     if pol in ctx.inputs.pollutants]
        if nutrients and any(all(k in row for k in RUSLE_REQUIRED_INPUTS)
                             and any(row.get(k, 0.) > 0. for k in nutrients)
                             for row in model.load_state.parameters):
            _overlap(metadata, "runoff_sediment_nutrients")
    if not ctx.coverage_totals:
        check("exposure.applicability", "INFO", "No field or wetland source treatments")
        return
    check("exposure.balance", "PASS", "Maximum absolute pathway mass residual",
          value=ctx.coverage_max_error, unit="kg/yr")
    if ctx.exposure is not None:
        _overlap(metadata, "efficiency_exposure")
    combined = {}
    for (cps, pollutant, path), totals in ctx.coverage_totals.items():
        labels = [quote(item, safe="").replace(".", "%2E") for item in (pollutant, path)]
        prefix = f"exposure.{cps}.{labels[0]}.{labels[1]}"
        group = combined.setdefault((cps, labels[0]), _Exposure())
        group.design += totals.design
        group.explicit_design += totals.explicit_design
        group.exposed += totals.exposed
        for entry in fields(totals):
            name = entry.name
            check(f"{prefix}.{name}", "INFO", f"CPS {cps} {pollutant} {path} {name.replace('_', ' ')} mass",
                  value=getattr(totals, name), unit="kg/yr")
        if totals.design > 0.:
            gap = ctx.exposure is not None and totals.implicit_design > 0.
            check(f"{prefix}.explicit_fraction", "WARNING" if gap else "INFO",
                  "Fraction of design mass with explicit exposure rules",
                  value=totals.explicit_design / totals.design, unit="fraction")
        if totals.explicit_design > 0.:
            check(f"{prefix}.exposed_fraction", "INFO", "Exposed share of explicitly modeled design mass",
                  value=totals.exposed / totals.explicit_design, unit="fraction")
    for (cps, label), group in combined.items():
        prefix = f"exposure_all_paths.{cps}.{label}"
        if group.design > 0.:
            check(f"{prefix}.explicit_fraction", "INFO", "Mass-weighted rule coverage across pathways",
                  value=group.explicit_design / group.design, unit="fraction")
        if group.explicit_design > 0.:
            check(f"{prefix}.exposed_fraction", "INFO", "Mass-weighted exposure of covered pathways",
                  value=group.exposed / group.explicit_design, unit="fraction")
