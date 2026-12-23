"""Render paper assets from the saved analysis. No model calls or rescoring."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from analyze_main_study import interval_and_test

ROUTES = "ABCD"
COLORS = dict(zip(ROUTES, ("#0072B2", "#D55E00", "#009E73", "#CC79A7")))
EFFORT = {"xhigh": "Extra High", "medium": "Medium", "mixed": "Mixed",
          "pooled": "Pooled", "gemini": "Gemini"}
PANEL = {"original": "Original", "remove_null_candidate": "Remove null",
         "replace_null_candidate": "Replace null"}
MEASURE = {
    "B_minus_A_full_pass": "B vs A · full pass",
    "C_minus_A_full_pass": "C vs A · full pass",
    "D_minus_A_full_pass": "D vs A · full pass",
    "C_minus_D_full_pass": "C vs D · full pass",
    "C_minus_B_false_rejection": "C vs B · false rejection",
    "C_minus_B_invalid_acceptance": "C vs B · invalid acceptance",
}
STAGES = {"A_assertion", "B_rewrite", "B_assertion", "C_rewrite", "C_assertion", "D_assertion"}


def block_key(row):
    return row["case"], row["repeat"]


def divide(numerator, denominator):
    return numerator / denominator if denominator else None


def percent(rate):
    return 100 * rate if rate is not None else None


def fraction(n, d):
    return f"{n}/{d}" if d else "n/a"


def executable(row):
    return bool(row.get("response") and row.get("verdicts")
                and all(v["verdict"] != "error" for v in row["verdicts"]))


def assertions(rows):
    return [r for r in rows if r["stage"].endswith("_assertion")]


def group_by(rows, key):
    result = defaultdict(list)
    for row in rows:
        result[key(row)].append(row)
    return dict(sorted(result.items()))


def route_metrics(rows):
    result = {}
    for route in ROUTES:
        stages = [row for row in rows if row["stage"][0] == route]
        outcomes = assertions(stages)
        verdicts = Counter((v["label"], v["verdict"]) for r in outcomes for v in r.get("verdicts", []))
        scheduled = len(outcomes)
        returned = sum(bool(row["response"]) for row in outcomes)
        ran = sum(executable(row) for row in outcomes)
        passed = sum(bool(row.get("full_pass")) for row in outcomes)
        tokens = sum(r["total_tokens"] for r in stages)
        reporting = sum(r["token_count_known"] for r in stages)
        durations = [r["requests_seconds"] for r in stages
                     if r.get("attempts_with_duration", r["attempts"]) == r["attempts"] == 1]
        valid_checked = verdicts["valid", "accept"] + verdicts["valid", "reject"]
        invalid_checked = verdicts["invalid", "accept"] + verdicts["invalid", "reject"]
        correct = verdicts["valid", "accept"] + verdicts["invalid", "reject"]
        candidate_errors = verdicts["valid", "error"] + verdicts["invalid", "error"]
        result[route] = dict(
            route=route, tasks=len({r["case"] for r in outcomes}), scheduled_assertions=scheduled,
            returned_assertions=returned, scored_assertions=sum(bool(r.get("verdicts")) for r in outcomes),
            executable=ran, full_pass=passed, executable_without_full_pass=ran - passed,
            returned_not_executable=returned - ran, missing=scheduled - returned,
            full_pass_pct=percent(divide(passed, scheduled)),
            full_pass_given_executable_pct=percent(divide(passed, ran)),
            executable_pct=percent(divide(ran, scheduled)),
            valid_accept=verdicts["valid", "accept"], valid_reject=verdicts["valid", "reject"],
            valid_error=verdicts["valid", "error"], invalid_accept=verdicts["invalid", "accept"],
            invalid_reject=verdicts["invalid", "reject"], invalid_error=verdicts["invalid", "error"],
            candidate_correct=correct, candidate_verdicts=sum(verdicts.values()),
            candidate_error_pct=percent(divide(candidate_errors, sum(verdicts.values()))),
            candidate_accuracy_pct=percent(divide(correct, sum(verdicts.values()))),
            candidate_accuracy_given_non_error_pct=percent(divide(correct, valid_checked + invalid_checked)),
            valid_non_error_checks=valid_checked, invalid_non_error_checks=invalid_checked,
            candidate_micro_false_rejection_pct=percent(divide(verdicts["valid", "reject"], valid_checked)),
            candidate_micro_invalid_acceptance_pct=percent(divide(verdicts["invalid", "accept"], invalid_checked)),
            scheduled_stages=len(stages), returned_stages=sum(bool(r["response"]) for r in stages),
            attempts=sum(r["attempts"] for r in stages), attempts_reporting_tokens=reporting,
            known_tokens=tokens if reporting else None,
            known_tokens_per_scheduled_assertion=divide(tokens, scheduled) if reporting else None,
            known_tokens_per_full_pass=divide(tokens, passed) if reporting else None,
            attempts_reporting_duration=sum(r.get("attempts_with_duration", r["attempts"]) for r in stages),
            recorded_request_seconds=sum(r["requests_seconds"] for r in stages),
            single_attempt_stages_in_latency_median=len(durations),
            median_single_attempt_seconds=median(durations) if durations else None,
        )
    return result


def effect_row(name, summary, scope):
    low, high = summary.get("ci95") or (None, None)
    return dict(scope=scope, contrast=name, blocks=summary.get("matched_blocks", summary.get("blocks")),
                tasks=summary["tasks"], estimate_pp=percent(summary["estimate"]), lower95_pp=percent(low),
                upper95_pp=percent(high), p_value=summary["p_value"], holm_p_value=summary.get("holm_p_value"))


def full_pass_pair(rows, left, right, scope):
    pairs = group_by(assertions(rows), block_key)
    counts, per_task = Counter(), defaultdict(list)
    for (case, _), block in pairs.items():
        outcomes = {row["stage"][0]: int(bool(row.get("full_pass"))) for row in block}
        a, b = outcomes[left], outcomes[right]
        counts[a, b] += 1
        per_task[case].append(a - b)
    differences = [mean(per_task[case]) for case in sorted(per_task)]
    metadata = dict(tasks=len(differences), blocks=len(pairs))
    result = dict(scope=scope, left=left, right=right, left_only=counts[1, 0], right_only=counts[0, 1],
                  both_pass=counts[1, 1], neither_pass=counts[0, 0], **metadata)
    effect = interval_and_test(differences)
    return result, effect_row(f"{left}_minus_{right}_full_pass", {**effect, **metadata}, scope)


def panel_tables(sensitivity):
    routes, contrasts, transitions = [], [], []
    for name, variant in sensitivity["panel_variants"].items():
        for route, row in variant["summary"]["conditions"].items():
            routes.append(dict(panel=name, route=route, scheduled=row["scheduled_assertions"],
                               full_pass=row["full_passes"], full_pass_pct=percent(divide(
                                   row["full_passes"], row["scheduled_assertions"]))))
        scopes = {"panel_specific": variant["summary"]["paired_comparisons"], "common_eligible": variant["common_eligible"]}
        for scope, comparisons in scopes.items():
            for contrast, entry in comparisons.items():
                contrasts.append(dict(panel=name, eligible_bc_blocks=len(variant["eligible"]),
                                      gained_bc_blocks=len(variant["new_pairs"]), lost_bc_blocks=len(variant["lost_pairs"]),
                                      **effect_row(contrast, entry, scope)))
        for metric in ("execution_transitions_affected", "pass_transitions_affected"):
            for label, count in variant[metric].items():
                transitions.append(dict(panel=name, metric=metric, transition=label, count=count))
    return routes, contrasts, transitions


def save_csv(path, rows):
    if not rows:
        raise ValueError(f"No data for {path.name}")
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def latex_table(path, rows, alignment):
    def escape(cell):
        return str(cell).replace("%", r"\%").replace("_", r"\_").replace("&", r"\&")
    lines = ["% Add a caption and label in the manuscript. Uses booktabs.",
             r"\begingroup\small\setlength{\tabcolsep}{3pt}",
             r"\begin{tabular}{" + alignment + "}", r"\toprule"]
    lines.append(" & ".join(map(escape, rows[0])) + r" \\")
    lines.append(r"\midrule")
    lines.extend(" & ".join(map(escape, row)) + r" \\" for row in rows[1:])
    lines.extend((r"\bottomrule", r"\end{tabular}", r"\endgroup", ""))
    path.write_text("\n".join(lines), encoding="utf-8")


def figures(directory, main, effects, panels, matched, influence, coverage):
    plt.rcParams.update({"font.size": 9, "font.family": "DejaVu Sans", "axes.spines.top": False,
                         "axes.spines.right": False, "pdf.fonttype": 42, "svg.fonttype": "none"})

    def save(fig, name):
        for ext in ("pdf", "svg", "png"):
            fig.savefig(directory / f"{name}.{ext}", dpi=300, bbox_inches="tight",
                        metadata={"CreationDate": None, "ModDate": None} if ext == "pdf" else
                        {"Date": None, "Creator": "CSE 791 paper analysis"} if ext == "svg" else None)
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(4.8, 2.9), layout="constrained")
    bases = [0] * len(ROUTES)
    for field, label, color in (
        ("full_pass", "Full pass", "#0072B2"),
        ("executable_without_full_pass", "Executable, failed panel", "#E69F00"),
        ("returned_not_executable", "Execution/scoring failure", "#B8BCC2"),
        ("missing", "No returned assertion", "#363E4B"),
    ):
        values = [main[r][field] for r in ROUTES]
        if any(values):
            bars = ax.bar(list(ROUTES), values, bottom=bases, label=label, color=color, width=.58)
            ax.bar_label(bars, labels=[str(v) if v else "" for v in values], label_type="center",
                         color="white" if field in ("full_pass", "missing") else "#202020")
            bases = [a + b for a, b in zip(bases, values)]
    ax.set(ylabel="Assertions", xlabel="Prompting route")
    ax.legend(frameon=False, fontsize=8, loc="lower center", bbox_to_anchor=(.5, 1.01), ncol=2)
    save(fig, "01_assertion_outcomes")

    fig, ax = plt.subplots(figsize=(5.6, 3.3), layout="constrained")
    shown = [row for row in effects if row["scope"] == "xhigh"]
    for i, row in enumerate(shown):
        x = row["estimate_pp"]
        color = "#6B7280" if row["analysis"] == "additional_exploratory" else "#0072B2"
        ax.errorbar(x, i, xerr=[[x - row["lower95_pp"]], [row["upper95_pp"] - x]],
                    fmt="o", color=color, capsize=3)
    ax.axvline(0, color="#444444", linestyle=":", linewidth=1)
    ax.set_yticks(range(len(shown)), [MEASURE[row["contrast"]] for row in shown])
    ax.invert_yaxis()
    ax.set_xlabel("Task-weighted difference (percentage points, 95% CI)")
    ax.legend(handles=[Line2D([], [], marker="o", color=color, label=label)
                       for color, label in (("#0072B2", "Archived contrasts"), ("#6B7280", "Additional exploratory"))],
              frameon=False, loc="lower center", bbox_to_anchor=(.5, 1.01), ncol=2, fontsize=8)
    save(fig, "02_paired_effects")

    fig, ax = plt.subplots(figsize=(4.8, 3), layout="constrained")
    for route in ROUTES:
        data = [next(r for r in panels if r["panel"] == p and r["route"] == route) for p in PANEL]
        ax.plot(list(PANEL.values()), [r["full_pass_pct"] for r in data], marker="o",
                color=COLORS[route], label=route)
    ax.set(ylabel="Full passes per scheduled assertion (%)", ylim=(0, 100))
    ax.legend(frameon=False, ncol=4, loc="lower center", bbox_to_anchor=(.5, 1.01))
    save(fig, "03_candidate_panel_sensitivity")

    fig, ax = plt.subplots(figsize=(4.8, 3), layout="constrained")
    for route, row in main.items():
        x = row["known_tokens_per_scheduled_assertion"] / 1_000
        y = row["full_pass_pct"]
        ax.scatter(x, y, color=COLORS[route], s=45)
        ax.annotate(route, (x, y), xytext=(5, -11 if route in "AC" else 5), textcoords="offset points")
    ax.margins(x=.18, y=.35)
    ax.set(xlabel="Logged tokens per scheduled assertion (thousands)", ylabel="Full pass rate (%)", ylim=(0, 100))
    save(fig, "04_tokens_and_quality")

    fig, ax = plt.subplots(figsize=(4.8, 3), layout="constrained")
    for j, system in enumerate(("Luna Extra High", "Gemini")):
        data = {r["route"]: r for r in matched if r["system"] == system}
        xs = [i + (j - .5) * .34 for i in range(4)]
        bars = ax.bar(xs, [data[r]["full_pass_pct"] for r in ROUTES], width=.34,
                      color=("#0072B2", "#B8BCC2")[j], label=system)
        ax.bar_label(bars, labels=[str(data[r]["full_pass"]) for r in ROUTES], padding=2)
    ax.set_xticks(range(4), list(ROUTES))
    ax.set(ylabel="Full pass rate (%)", xlabel="Prompting route", ylim=(0, 100))
    ax.legend(frameon=False)
    save(fig, "05_matched_model_setups")

    fig, ax = plt.subplots(figsize=(5.6, 3.0), layout="constrained")
    names = list(dict.fromkeys(row["contrast"] for row in influence))
    for i, name in enumerate(names):
        data = [row for row in influence if row["contrast"] == name]
        ax.scatter([r["without_task_pp"] for r in data], [i] * len(data), color="#0072B2", s=16, alpha=.5)
        ax.scatter(data[0]["pooled_pp"], i, color="#D55E00", marker="D", s=25)
    ax.axvline(0, color="#444444", linestyle=":", linewidth=1)
    ax.set_yticks(range(len(names)), [MEASURE[name] for name in names])
    ax.invert_yaxis()
    ax.set_xlabel("Pooled estimate after leaving out one task (percentage points)")
    ax.legend(handles=[Line2D([], [], marker=marker, color=color, linestyle="none", label=label)
                       for marker, color, label in (("o", "#0072B2", "One task omitted"),
                                                    ("D", "#D55E00", "Full pooled estimate"))],
              frameon=False, loc="lower center", bbox_to_anchor=(.5, 1.01), ncol=2, fontsize=8)
    save(fig, "06_leave_one_task_out")

    fig, ax = plt.subplots(figsize=(4.8, 2.7), layout="constrained")
    labels = [row["scope"] for row in coverage]
    eligible = [row["eligible_bc_blocks"] for row in coverage]
    excluded = [row["scheduled_blocks"] - row["eligible_bc_blocks"] for row in coverage]
    ax.bar(labels, eligible, color="#0072B2", label="B and C executable")
    ax.bar(labels, excluded, bottom=eligible, color="#B8BCC2", label="Outside paired error analysis")
    ax.set_ylabel("Task-repeat blocks")
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(.5, 1.01), fontsize=8)
    save(fig, "07_paired_error_coverage")


def generate(destination):
    luna_dir = ROOT / "reproduction_data/main_luna_codex_v1"
    gemini_dir = ROOT / "reproduction_data/main_gemini_v1"
    hashes = {}

    def read(path):
        raw = path.read_bytes()
        hashes[path.relative_to(ROOT).as_posix()] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)

    analysis = luna_dir / "analysis"
    luna = read(analysis / "stage_results.json")
    gemini = read(gemini_dir / "stage_results.json")
    archived = read(analysis / "main_analysis.json")
    sensitivity = read(analysis / "sensitivity.json")
    inclusion = read(analysis / "case_inclusion.json")
    usage = read(analysis / "usage.json")
    provider = read(analysis / "model_comparison.json")
    restriction = read(analysis / "restriction_audit.json")
    closure = read(luna_dir / "protocol/closure.json")
    groups = group_by(luna, block_key)
    sources = {row["case"]: row["source"] for row in inclusion}
    scopes = defaultdict(list, pooled=luna)
    for rows in groups.values():
        if len(rows) != len(STAGES) or {row["stage"] for row in rows} != STAGES:
            raise ValueError("Expected one row per scheduled stage in each Luna block")
        efforts = {row["reasoning_effort"] for row in rows}
        effort = next(iter(efforts)) if len(efforts) == 1 else "mixed"
        scopes[effort].extend(rows)
    ordered = ("xhigh", "medium", "mixed", "pooled")
    scopes = {key: scopes[key] for key in ordered}
    metrics = {scope: route_metrics(rows) for scope, rows in scopes.items()}
    main = metrics["xhigh"]
    primary_blocks = set(map(block_key, scopes["xhigh"]))
    gemini_matched = [r for r in gemini if block_key(r) in primary_blocks]

    if len(luna) != 540 or len(groups) != 90 or len(primary_blocks) != 81:
        raise ValueError("Unexpected Luna study coverage")
    for name, data in (("Luna", scopes["xhigh"]), ("Gemini", gemini_matched)):
        if Counter((block_key(r), r["stage"]) for r in data) != Counter(
            (key, stage) for key in primary_blocks for stage in STAGES
        ):
            raise ValueError(f"{name} does not have the required matched schedule")
    for scope in ("xhigh", "medium", "pooled"):
        saved = archived if scope == "pooled" else archived["effort_strata"][scope]["summary"]
        for route, summary in saved["conditions"].items():
            checks = {"full_pass": "full_passes", "scheduled_assertions": "scheduled_assertions",
                      "known_tokens": "known_total_tokens", "returned_assertions": "returned_assertions"}
            for current, previous in checks.items():
                if metrics[scope][route][current] != summary[previous]:
                    raise ValueError(f"Saved result mismatch for {scope} {route} {current}")

    effects, pair_counts = [], []
    for scope in ordered:
        if scope == "mixed":
            continue
        saved = archived if scope == "pooled" else archived["effort_strata"].get(scope, {})
        comparisons = saved.get("summary", saved).get("paired_comparisons", {})
        for contrast, entry in comparisons.items():
            effects.append(dict(analysis="archived", **effect_row(contrast, entry, scope)))
        for left, right in ("BA", "CA", "DA", "CD", "CB", "DB"):
            counts, paired = full_pass_pair(scopes[scope], left, right, scope)
            pair_counts.append(counts)
            if paired["contrast"] in comparisons:
                reference = effect_row(paired["contrast"], comparisons[paired["contrast"]], scope)
                for field in ("estimate_pp", "lower95_pp", "upper95_pp", "p_value", "blocks", "tasks"):
                    if paired[field] != reference[field]:
                        raise ValueError(f"Paired result mismatch for {scope} {paired['contrast']} {field}")
            else:
                effects.append(dict(analysis="additional_exploratory", **paired))
    panels, panel_effects, transitions = panel_tables(sensitivity)
    matched = [dict(system=system, **row) for system, rows in
               (("Luna Extra High", main), ("Gemini", route_metrics(gemini_matched))) for row in rows.values()]
    influence = [dict(contrast=name, omitted_task=case, without_task_pp=percent(value),
                      pooled_pp=percent(entries["full_estimate"]))
                 for name, entries in sensitivity["leave_task_out_estimates"].items()
                 for case, value in entries.items() if case != "full_estimate"]
    inclusion_by_key = {(r["case"], r["round"]): r for r in inclusion}
    if set(inclusion_by_key) != set(groups):
        raise ValueError("Inclusion ledger and stage blocks disagree")
    coverage = []
    for scope, rows in scopes.items():
        keys = set(map(block_key, rows))
        eligible = [key for key in keys if inclusion_by_key[key]["eligible"]]
        coverage.append(dict(scope=EFFORT[scope], scheduled_blocks=len(keys), eligible_bc_blocks=len(eligible),
                             ineligible_bc_blocks=len(keys) - len(eligible), tasks=len({key[0] for key in keys}),
                             eligible_bc_tasks=len({key[0] for key in eligible}),
                             scheduled_stages=len(rows), returned_stages=sum(bool(r["response"]) for r in rows),
                             stage_attempts=sum(r["attempts"] for r in rows)))
    coverage_cross = Counter((row["source"], row["round"], row["B"], row["C"], row["eligible"])
                             for row in inclusion)
    source_repeat = []
    for scope in ("xhigh", "pooled"):
        for dimension, split in (("dataset", lambda r: sources[r["case"]]), ("repeat", lambda r: r["repeat"])):
            for value, rows in group_by(scopes[scope], split).items():
                source_repeat.extend(dict(scope=scope, dimension=dimension, group=value, **row)
                                     for row in route_metrics(rows).values())
    task_repeat = []
    for scope in ("xhigh", "pooled"):
        for case, rows in group_by(scopes[scope], lambda r: r["case"]).items():
            for route, row in route_metrics(rows).items():
                task_repeat.append(dict(scope=scope, task=case, source=sources[case], route=route,
                                        available_repeats=row["scheduled_assertions"], full_pass=row["full_pass"],
                                        executable=row["executable"]))
    stage_usage = []
    for (effort, stage), rows in group_by(luna, lambda r: (r["reasoning_effort"], r["stage"])).items():
        stage_usage.append(dict(effort=effort, stage=stage, stages=len(rows),
                                attempts=sum(r["attempts"] for r in rows),
                                attempts_reporting_tokens=sum(r["token_count_known"] for r in rows),
                                known_tokens=sum(r["total_tokens"] for r in rows),
                                requests_seconds=sum(r["requests_seconds"] for r in rows),
                                median_stage_seconds=median(r["requests_seconds"] for r in rows)))
    token_types = []
    for scope, section in {"pooled": usage, **usage["by_reasoning_effort"]}.items():
        for route in ROUTES:
            for metric, data in section[route]["usage"].items():
                token_types.append(dict(scope=scope, route=route, metric=metric, **data))
    other_sensitivities = {"first_round": sensitivity["first_round"], "complete_tasks": sensitivity["complete_tasks"]}
    for key, entry in sensitivity["expanded_on_same_tasks"].items():
        other_sensitivities[f"expanded_subset_{key}"] = entry
    for key, entry in sensitivity["leave_source_out"].items():
        other_sensitivities[f"exclude_{key}"] = entry
    robustness = [effect_row(key, entry, scope) for scope, section in other_sensitivities.items()
                  for key, entry in section["paired_comparisons"].items()]
    robustness_counts = [dict(scope=scope, route=route, scheduled=entry["scheduled_assertions"],
                              full_pass=entry["full_passes"],
                              full_pass_pct=percent(divide(entry["full_passes"], entry["scheduled_assertions"])))
                         for scope, section in other_sensitivities.items()
                         for route, entry in section["conditions"].items()]
    bounds = [dict(assumption=key, contrast=name, lower_pp=percent(values[0]), upper_pp=percent(values[1]))
              for key in ("unscored_bounds", "unscored_and_error_bounds")
              for name, values in sensitivity[key].items()]
    audit_counts = [dict(category=key, count=count, returned_rewrites=restriction["returned_B_rewrites"],
                         scheduled_rewrites=restriction["scheduled_B_rewrites"])
                    for key, count in restriction["category_counts"].items()]
    cross_provider = [dict(system=system, **effect_row(name, entry, "within_system_original"))
                      for system, entries in provider["within_system_original"].items()
                      for name, entry in entries.items()]
    cross_provider += [dict(system=system, **effect_row(name, entry, "archived_common_set"))
                       for name, entries in provider["common_set"].items() for system, entry in entries.items()]
    tables = {
        "route_metrics": [dict(scope=scope, **row) for scope, data in metrics.items() for row in data.values()],
        "paired_effects": effects,
        "paired_pass_crosstabs": pair_counts,
        "coverage": coverage,
        "bc_inclusion_by_source_repeat": [
            dict(source=source, repeat=rep, B=b, C=c, eligible=eligible, blocks=count)
            for (source, rep, b, c, eligible), count in sorted(coverage_cross.items())
        ],
        "route_metrics_by_source_or_repeat": source_repeat,
        "task_repeat_passes": task_repeat,
        "panel_pass_rates": panels,
        "panel_paired_effects": panel_effects,
        "panel_transitions": transitions,
        "robustness_effects": robustness,
        "robustness_pass_rates": robustness_counts,
        "missing_and_error_bounds": bounds,
        "leave_one_task_out": influence,
        "matched_model_setups": matched,
        "archived_model_effects": cross_provider,
        "gemini_route_metrics": list(route_metrics(gemini).values()),
        "stage_usage": stage_usage,
        "token_fields": token_types,
        "rewrite_scan": audit_counts,
    }

    table_dir = destination / "tables"
    figure_dir = destination / "figures"
    table_dir.mkdir(parents=True, exist_ok=True)
    figure_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        save_csv(table_dir / f"{name}.csv", rows)
    latex_table(table_dir / "main_results.tex",
                [["Route", "Full pass", "Executable", "Tokens/assertion"]] +
                [[route, fraction(row["full_pass"], row["scheduled_assertions"]),
                  fraction(row["executable"], row["scheduled_assertions"]),
                  f"{row['known_tokens_per_scheduled_assertion']:,.0f}"]
                 for route, row in main.items()], "lrrr")
    latex_table(table_dir / "panel_sensitivity.tex",
                [["Panel", *ROUTES]] + [[label] + [
                    fraction(row["full_pass"], row["scheduled"]) for row in panels if row["panel"] == panel
                ] for panel, label in PANEL.items()], "lrrrr")
    table_names = ("B_minus_A_full_pass", "C_minus_D_full_pass", "C_minus_B_false_rejection",
                   "C_minus_B_invalid_acceptance")
    table_labels = ("B vs A pass", "C vs D pass", "C vs B FR", "C vs B IA")
    table_effects = {r["contrast"]: r for r in effects if r["scope"] == "xhigh"}
    latex_table(table_dir / "paired_effects.tex",
                [["Comparison", "Blocks", "Tasks", "Effect (pp)", "95% CI"]] + [
                    [label, r["blocks"], r["tasks"], f"{r['estimate_pp']:+.1f}",
                     f"[{r['lower95_pp']:+.1f}, {r['upper95_pp']:+.1f}]"]
                    for name, label in zip(table_names, table_labels) for r in [table_effects[name]]
                ], "lrrrr")
    figures(figure_dir, main, [r for r in effects if r["contrast"] in MEASURE], panels, matched, influence, coverage)
    manifest = dict(python=sys.version.split()[0], matplotlib=matplotlib.__version__, luna_closure=closure,
                    inputs_sha256=hashes, table_rows={name: len(rows) for name, rows in tables.items()},
                    luna_primary_blocks=len(primary_blocks), luna_all_blocks=len(groups),
                    figure_stems=sorted(file.stem for file in figure_dir.glob("*.pdf")))
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(tables)} CSV tables, 3 LaTeX tables, and 7 figures in PDF, SVG, and PNG.")
    print(f"Verified {len(primary_blocks)} primary blocks within {len(groups)} scheduled blocks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "output")
    generate(parser.parse_args().output)
