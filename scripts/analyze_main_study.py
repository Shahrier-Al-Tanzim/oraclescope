"""Whole-task paired comparisons on the saved held-out study verdicts."""
from collections import Counter, defaultdict
from itertools import product
import random
from statistics import mean


def rate(verdicts, label, error):
    selected = [row for row in verdicts if row["label"] == label and row["verdict"] != "error"]
    return (sum(row["verdict"] == error for row in selected) / len(selected)) if selected else None


def interval_and_test(values):
    if not values:
        return {"estimate": None, "ci95": None, "p_value": None}
    count = len(values)
    estimate = mean(values)
    rng = random.Random(7912026)
    replicates = sorted(mean(rng.choices(values, k=count)) for _ in range(10_000))
    nonzero = [value for value in values if value]
    if not nonzero:
        probability = 1.0
    elif len(nonzero) <= 16:
        draws = list(product((-1, 1), repeat=len(nonzero)))
        threshold = abs(sum(values)) - 1e-12
        probability = sum(abs(sum(sign * value for sign, value in zip(draw, nonzero))) >= threshold for draw in draws) / len(draws)
    else:
        threshold = abs(sum(values)) - 1e-12
        hits = sum(abs(sum(rng.choice((-1, 1)) * value for value in nonzero)) >= threshold for _ in range(10_000))
        probability = (hits + 1) / 10_001
    return {"estimate": estimate, "ci95": [replicates[249], replicates[9749]], "p_value": probability}


def summarize(rows):
    blocks = defaultdict(dict)
    totals = {condition: Counter() for condition in "ABCD"}
    for row in rows:
        condition = row["stage"][0]
        summary = totals[condition]
        summary.update({"attempts_all_stages": row["attempts"], "known_total_tokens": row["total_tokens"],
                        "attempts_with_known_tokens": row["token_count_known"],
                        "requests_seconds": row["requests_seconds"]})
        if row["stage"].endswith("_assertion"):
            blocks[(row["case"], row["repeat"])][condition] = row
            summary.update({"scheduled_assertions": 1, "attempted_assertion_requests": row["attempts"],
                            "returned_assertions": int(row["response"]), "full_passes": int(bool(row.get("full_pass")))})
            for verdict in row.get("verdicts", []):
                summary[f'{verdict["label"]}_{verdict["verdict"]}'] += 1

    measures = {
        "C_minus_B_false_rejection": ("C", "B", "valid", "reject"),
        "C_minus_B_invalid_acceptance": ("C", "B", "invalid", "accept"),
        "C_minus_D_full_pass": ("C", "D", None, None),
        "B_minus_A_full_pass": ("B", "A", None, None),
    }
    contrasts = {}
    for name, (left, right, label, error) in measures.items():
        paired = defaultdict(list)
        for (case, _), block in blocks.items():
            a, b = block[left], block[right]
            if label is None:
                paired[case].append(int(bool(a.get("full_pass"))) - int(bool(b.get("full_pass"))))
            elif all(row.get("verdicts") and all(v["verdict"] != "error" for v in row["verdicts"]) for row in (a, b)):
                left_rate, right_rate = rate(a["verdicts"], label, error), rate(b["verdicts"], label, error)
                if left_rate is not None and right_rate is not None:
                    paired[case].append(left_rate - right_rate)
        task_values = [mean(paired[case]) for case in sorted(paired)]
        contrasts[name] = {"tasks": len(task_values), "matched_blocks": sum(map(len, paired.values())),
                           **interval_and_test(task_values)}
    primary = sorted(((value["p_value"], key) for key, value in contrasts.items()
                      if not key.startswith("B_minus_A") and value["p_value"] is not None))
    adjusted = 0
    for index, (probability, key) in enumerate(primary):
        adjusted = max(adjusted, min(1, probability * (3 - index)))
        contrasts[key]["holm_p_value"] = adjusted
    return {"conditions": {key: dict(value) for key, value in totals.items()}, "paired_comparisons": contrasts}
