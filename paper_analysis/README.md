# Paper analysis and figures

This folder regenerates publication assets from the archived Luna and Gemini results. It reads saved verdicts, usage and sensitivity analyses. It requires neither API credentials nor model calls. The generator leaves the study data and manuscript intact.

## Reproduce the outputs

From the repository root in PowerShell, using Python 3.11:

~~~powershell
python -m venv .venv-paper
.\.venv-paper\Scripts\python.exe -m pip install -r .\paper_analysis\requirements.txt
.\.venv-paper\Scripts\python.exe .\paper_analysis\generate.py
~~~

If your environment already has the pinned packages, run the final command using `python`. Matplotlib renders the charts and uses NumPy. Python’s standard library handles CSV, JSON, hashing and descriptive statistics. Paired tests reuse the repository’s `interval_and_test` implementation. Use `--output PATH` to generate into another directory. The output manifest records the input hashes, environment and coverage.

## Figures and what to put in the paper

Start with the **paired effects figure**, **main results table** and **panel sensitivity table or figure**. If space permits, add the assertion outcomes or tokens figure to explain how the differences arose. Put the matched model comparison, inclusion and leave-one-task-out figures in supplementary material.

| Figure | Population | What it shows |
|---|---|---|
| 01 Assertion outcomes | 81 Extra High blocks | Full pass, executable with a panel failure, returned with execution or scoring failure, and missing assertions when present. |
| 02 Paired effects | Extra High | Task-weighted differences and 95% intervals. Blue shows archived contrasts. Gray shows additional exploratory comparisons against A. |
| 03 Candidate panel sensitivity | All 90 Luna blocks, pooled | The effects of removing or replacing the null-containing invalid candidate in 19 tasks. Both variants yield identical pooled route totals here. |
| 04 Tokens and quality | Extra High | Logged all-stage tokens per scheduled assertion versus the full pass rate. Rewrite routes include the rewrite and assertion calls. |
| 05 Matched model setups | Same 81 task-repeat blocks for each system | Full passes under Luna Extra High and Gemini 3.5 Flash-Lite, with identical route denominators. This is an exploratory comparison of the tested setups. |
| 06 Leave one task out | All Luna blocks, pooled | Blue dots show the estimate after omitting each eligible task. The orange diamond marks the pooled estimate on all eligible tasks. Points can overlap. |
| 07 Paired error coverage | Extra High, Medium, mixed, pooled | Blocks with two executable assertions for the B–C error comparison. The pooled column includes the other three columns. |

Each figure is available as vector PDF and SVG and as 300 DPI PNG. Use PDF for LaTeX. The three generated TeX fragments use `booktabs`. Add captions and labels in the paper. In the paired table caption, define FR as false rejection and IA as invalid acceptance. The example assumes the generated folders sit alongside the main LaTeX source.

~~~latex
\usepackage{graphicx}
\usepackage{booktabs}

% In the document body
\noindent\includegraphics[width=\columnwidth]{figures/02_paired_effects.pdf}
\input{tables/main_results.tex}
~~~

## Table and metric inventory

CSV rates and percentage-point differences have full computational precision. The paper tables round percentages and their intervals to one decimal and tokens to the nearest whole token. Empty CSV fields mark unavailable or inapplicable values.

| CSV | Metrics and comparisons |
|---|---|
| `route_metrics` | A–D by reasoning-effort block cohort and pooled Luna. Scheduled, returned, scored, executable, full pass, pass given execution, candidate verdict counts and rates, all-stage requests, token coverage, elapsed request time and median call time for single-attempt stages. |
| `paired_effects` | Archived B–A and C–D full-pass contrasts and B–C candidate error contrasts, with the signed contrast defined as C minus B for errors. Includes all six full-pass pairs, task and block counts, effect, CI, raw p-value and archived Holm adjustment where available. Additional pairs are exploratory. |
| `paired_pass_crosstabs` | For each full-pass pair, left-only, right-only, both and neither pass. |
| `coverage`, `bc_inclusion_by_source_repeat` | Task, block and stage counts, eligibility and B/C execution by source and repeat. |
| `route_metrics_by_source_or_repeat`, `task_repeat_passes` | Descriptive dataset and repetition breakdowns, plus per-task pass and execution counts across available repeats. |
| `panel_pass_rates`, `panel_paired_effects`, `panel_transitions` | Original, removal and replacement panels. Full passes, paired effects on each panel’s eligible blocks and on common eligible blocks, and execution and pass transitions on affected tasks. |
| `robustness_effects`, `robustness_pass_rates` | First repeat, complete tasks, expanded versus original panels on the same 20 tasks, and leave-one-source-out reruns of summaries. These are pooled diagnostics. |
| `missing_and_error_bounds`, `leave_one_task_out` | Archived pass-effect bounds under uncertainty about unscored outcomes and execution failures, plus influence of dropping an individual task. Bounds are pooled block-weighted sensitivity bounds. |
| `matched_model_setups`, `gemini_route_metrics`, `archived_model_effects` | Descriptive same-block Luna Extra High versus Gemini success and coverage, full scheduled Gemini route summaries, and archived provider-specific paired effects and interactions. The archived interactions use pooled Luna and contrast-specific matching. The 81-block comparison uses a different cohort. |
| `stage_usage`, `token_fields` | Rewrite and assertion cost by reasoning effort, plus token fields with logging coverage. Token categories can overlap. Request time excludes idle time and time between calls. |
| `rewrite_scan` | Automated categories for ordinary B rewrites. The restricted source archive holds the examples for manual review before quoting. |

## Denominators and inference

- A is direct assertion generation. B adds an ordinary rewrite. C adds a rewrite with a reminder. D adds the reminder directly to assertion generation. Each task-repeat block contains four assertions and two rewrites.
- There are **30 tasks and 90 task-repeat blocks**. Exactly **81** complete blocks used Luna Extra High for all six stages. **Eight** used Medium throughout and **one** spans the effort change. Pooled results combine those cohorts. Comparisons between reasoning efforts are descriptive because effort changed in collection order. The provider comparison also differs in model, interface and reasoning configuration.
- **Full pass per scheduled assertion** credits an assertion only when it accepts every valid output and rejects every invalid output in its panel. Execution and missing or unscored outcomes remain visible in the denominator. A full pass measures success on the finite panel.
- **Candidate accuracy** credits correctly accepted valid outputs and correctly rejected invalid outputs over logged candidate verdicts, including errors in the denominator. The alternate accuracy rate excludes errors. Candidate-level counts aggregate checks of unequal panels and are descriptive.
- **False rejection** is rejected valid outputs divided by valid outputs with a non-error verdict. **Invalid acceptance** is accepted invalid outputs divided by invalid outputs with a non-error verdict. The descriptive candidate-micro rates pool non-error verdicts, even from assertions that encountered errors on other candidates. The paired B–C inference uses only blocks where **both** assertions executed on the whole panel. On the original Extra High panel this was **46/81 blocks across 19 tasks**.
- **Task-weighted paired effects** compare the two routes within each eligible task-repeat block, average across eligible repeats within a task, then weight each task equally. The existing implementation uses 10,000 task-level percentile bootstrap replicates and two-sided task-level sign-flip tests with a fixed seed. Archived Holm p-values cover the three prespecified contrasts in the analysis implementation. Exploratory comparisons do not have a multiplicity-adjusted p-value.
- **Sensitivity results** describe changing the panel while holding generated assertions fixed. The main analyses of success and cost use 81 Extra High blocks. The archived sensitivity results on 90 blocks are pooled, so label them explicitly. Label review remains separate from this reproduction.
- **Usage** uses provider-reported values. Known-token metrics include the tokens logged by both stages for rewrite routes. Token totals do not establish billable cost or Codex quota use. Missing token fields are exposed alongside their reporting coverage.
- **RQ1 restriction tracing** relies on an automated rewrite scan and selected examples, with no independent human adjudication. The count of explicit retained-choice wording does not estimate the prevalence of semantic restrictions.

## Verified numbers to use

The main Extra High full-pass counts are **A 43/81, B 47/81, C 39/81 and D 44/81**. B minus A is **+4.4 percentage points** with a 95% interval of **−6.7 to +14.4**. For the pooled original panel the counts are **44, 47, 40 and 45 out of 90**. After either panel change they are **73, 71, 69 and 77 out of 90**. Report both results because the ordering of B and A changes.

The 81-block matched setup comparison is **Luna 173/324** and **Gemini 74/324**. The generator checks coverage, route counts, token totals and archived full-pass contrasts before rendering. It reads the saved verdicts and does not re-execute generated assertions.
