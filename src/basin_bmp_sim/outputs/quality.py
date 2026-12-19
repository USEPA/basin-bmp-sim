"""Derive portable study QA from the same verified summaries as the decision report."""
from collections import Counter
import csv
from io import StringIO

from basin_bmp_sim.common.json_io import canonical_json, publish_bytes, publish_json
from basin_bmp_sim.common.provenance import _file_content_sha256
from basin_bmp_sim.common.quality import finding, outcome


def study_checks(summaries, index=None):
    """Group one set of verified strategy results without rereading model inputs.

    Parameters
    ----------
    summaries : dict
        Strategy name to completed stream summary.
    index : int, optional
        One-based independent replication index.

    Returns
    -------
    dict
        Strategy checks, comparisons and the number of findings at each severity.
    """
    strategies = {}
    for name, summary in summaries.items():
        qa = summary.get("qa")
        if qa is None:
            qa = dict(status="INFO", checks={}, findings=[
                finding("execution.unavailable", "INFO", "Run predates QA collection. No checks inferred.")
            ])
        strategies[name] = qa
    from basin_bmp_sim.analysis.experiment_qa import compare
    comparisons = compare({name: qa.get("experiment") for name, qa in strategies.items()})
    identities = {}
    for name, qa in strategies.items():
        for code, row in qa["checks"].items():
            if "identity" in row:
                identities.setdefault(code, {})[name] = row["identity"]
    if len(strategies) > 1:
        for code, items in sorted(identities.items()):
            same = len(items) == len(strategies) and len(set(items.values())) == 1
            comparisons.append(finding("comparison.shared_state", "PASS" if same else "WARNING",
                                       "Shared state matches across strategies." if same
                                       else "Shared state differs or is absent for some strategies.",
                                       context=dict(check=code, available=sorted(items))))
    rows = list(comparisons)
    for qa in strategies.values():
        rows.extend(qa["checks"].values())
        rows.extend(qa["findings"])
        rows.extend(qa.get("experiment", {}).get("findings", []))
    return dict(replication=index, status=outcome(rows), counts=dict(Counter(r["status"] for r in rows)),
                strategies=strategies, comparisons=comparisons)


def _csv_report(groups, findings):
    """Flatten study evidence into a spreadsheet-friendly findings table.

    Parameters
    ----------
    groups : list
        Per-study evidence, including model summaries and comparisons.
    findings : list
        Optional precision findings across all repeats.

    Returns
    -------
    bytes
        UTF-8 CSV with one row per finding, including counts and units.
    """
    buffer = StringIO(newline="")
    columns = ("replication", "strategy", "status", "code", "message", "count",
               "warnings", "unit", "value", "minimum", "maximum", "sum", "context")
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()

    def write(index, name, entry):
        """Emit one row, keeping user labels inert in spreadsheet programs.

        Parameters
        ----------
        index : int or None
            One-based repeat number, when applicable.
        name : str
            Strategy name or an empty string for comparisons.
        entry : dict
            One finding or check aggregate.
        """
        row = {key: entry.get(key) for key in columns}
        row.update(replication=index, strategy=name, count=entry.get("count", 1),
                   warnings=entry.get("counts", {}).get("WARNING", int(entry["status"] == "WARNING")),
                   context=canonical_json(entry["context"]) if "context" in entry else "")
        for key, value in row.items():
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                row[key] = "'" + value
        writer.writerow(row)

    for group in groups:
        index = group["replication"]
        for name, qa in group["strategies"].items():
            for item in (*qa["findings"], *qa["checks"].values(), *qa.get("experiment", {}).get("findings", [])):
                write(index, name, item)
        for item in group["comparisons"]:
            write(index, "", item)
    for item in findings:
        write(None, "", item)
    return buffer.getvalue().encode("utf-8")


def publish_qa(out, groups, precision=None):
    """Write check counts and evidence before the report completion marker.

    Parameters
    ----------
    out : pathlib.Path
        Reserved report directory.
    groups : list of dict
        One ordinary study or all its separate independent replications.
    precision : dict, optional
        Numerical precision estimates across independent repeats.

    Returns
    -------
    dict
        Manifest fields binding both QA artifacts to the completed report.
    """
    if not groups:
        raise ValueError("Expected at least one verified study for QA")
    counts = Counter()
    for group in groups:
        counts.update(group["counts"])
    findings = [] if precision is None else precision["findings"]
    counts.update(r["status"] for r in findings)
    report = dict(schema_version=1, kind="bmp_study_qa", status=outcome([*groups, *findings]),
                  counts=dict(counts), studies=groups)
    if precision is not None:
        report["precision"] = precision
    path = out / "qa_report.json"
    publish_json(path, report)
    table = out / "qa_findings.csv"
    publish_bytes(table, _csv_report(groups, findings))
    return dict(qa_report_sha256=_file_content_sha256(path), qa_findings_sha256=_file_content_sha256(table))
