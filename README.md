# OracleScope

OracleScope studies how large language models generate software test oracles when a requirement allows multiple valid outputs. A test oracle decides whether an observed output satisfies the requirement.

For example, a function might be allowed to return `[2, 5]` or `[5, 2]`. An assertion that checks for exactly `[2, 5]` would fail a correct implementation that returns `[5, 2]`. OracleScope measures whether prompting changes help avoid that kind of mistake and how the choice of evaluation examples affects the conclusions.

[Study design](#study-design) · [Main findings](#main-findings) · [Reproduce the results](#reproduce-the-results) · [Use the figures and tables](#use-the-figures-and-tables)

## What this project did

1. **Built a held-out evaluation.** Selected 30 software tasks from ClarifyCodeBench, LeetCode public statements, and VALTEST. Each task's evaluation panel contains examples of valid and invalid outputs for its requirement.
2. **Compared four prompting routes.** Ran all four routes on each task and repeated the block three times. The Luna run returned 540 replies across 90 blocks, including 180 rewrites and 360 assertions.
3. **Scored the generated assertions.** Executed each assertion against its task's candidate outputs. Recorded wrong judgments and execution errors, then compared routes within the same task and repeat.
4. **Checked sensitivity and cost.** Held the generated assertions fixed while changing an invalid candidate in 19 tasks. Measured logged tokens and request time, and compared Luna and Gemini on matching task-repeat blocks.
5. **Packaged the evidence.** Saved a reduced evaluation snapshot and built a Python generator for the paper figures, CSV data, and LaTeX tables.

## Study design

| Route | Prompting strategy | Calls per task-repeat |
| --- | --- | ---: |
| A | Generate an assertion directly from the original requirement. | 1 |
| B | Rewrite the requirement, then generate an assertion from the rewrite. | 2 |
| C | Add a reminder to preserve valid alternatives during rewriting, then generate an assertion from the rewrite. | 2 |
| D | Add the reminder while generating an assertion directly from the original requirement. | 1 |

A **task-repeat block** contains the six calls needed for all four routes. The first 50 Luna calls used Medium and the remaining 490 used Extra High. This produced **81 complete Extra High blocks**, **8 complete Medium blocks**, and **1 block spanning the effort change**. The main analysis compares routes within the 81 Extra High blocks. Pooled diagnostics use all 90 blocks.

### How success was measured

- **Full pass.** The assertion accepts every valid output and rejects every invalid output in the panel. The pass rate uses all scheduled assertions as its denominator.
- **Executable assertion.** The assertion evaluates the complete candidate panel without an execution error. It can still misclassify outputs.
- **False rejection and invalid acceptance.** A false rejection occurs when an assertion rejects a valid output. An invalid acceptance occurs when it accepts an invalid output.
- **Paired effect.** Subtract one route's result from the other's in the same task-repeat block, then average within each task and weight tasks equally. The analysis reports 95% task-level bootstrap intervals. The B–C candidate-error comparisons use blocks where both assertions were executable.
- **Logged tokens.** For B and C, token use includes both the rewrite and assertion calls. The tables record how many attempts supplied usage data.

The [analysis guide](paper_analysis/README.md) defines the additional rates, denominators, and sensitivity checks.

## Main findings

| Route | Full passes, Extra High | Executable, Extra High | Logged tokens per scheduled assertion |
| --- | ---: | ---: | ---: |
| A | 43/81 | 49/81 | 7,833 |
| B | 47/81 | 53/81 | 15,516 |
| C | 39/81 | 49/81 | 15,563 |
| D | 44/81 | 50/81 | 7,893 |

- **Ordinary rewriting had a small, uncertain lead.** B minus A was **+4.4 percentage points**, with a 95% confidence interval of **−6.7 to +14.4**. B used about twice as many logged tokens per scheduled assertion as A.
- **The ranking depended on the invalid examples.** Across all 90 Luna blocks, the original panel gave A **44/90** and B **47/90**. After removing the null-containing invalid candidate or replacing it with another invalid output of the expected type, A reached **73/90** and B **71/90**. Both changes gave the same pooled full-pass counts.
- **The matched model comparison was exploratory.** Across the same 81 task-repeat blocks and four routes, Luna Extra High passed **173/324** assertions and Gemini 3.5 Flash-Lite passed **74/324**. The model, reasoning configuration, and interface differed between the setups.

The results describe the archived panels on these 30 tasks. Independent candidate-label adjudication remains open. Comparisons between Luna reasoning efforts are descriptive because the cohorts ran at different points in the collection schedule.

## Reproduce the results

The repository bundles **saved candidate verdicts, stage timings, token counts, and analysis summaries**. The commands below regenerate the figures and tables from that snapshot. The generation prompts, raw model replies, candidate values, and private answer keys remain in the study workspace. Rerunning model generation or executing the original assertions requires those study inputs separately.

### Requirements

- Git and read access to this private repository
- Python **3.11** with `pip` and `venv`
- The [pinned Python dependencies](paper_analysis/requirements.txt)

The renderer uses the bundled data and makes no model calls. Dependency installation requires access to the package index or local copies of the dependencies.

### Windows PowerShell

~~~powershell
git clone https://github.com/Shahrier-Al-Tanzim/oraclescope.git
cd oraclescope
python --version
python -m venv .venv-paper
.\.venv-paper\Scripts\python.exe -m pip install -r .\paper_analysis\requirements.txt
.\.venv-paper\Scripts\python.exe .\paper_analysis\generate.py --output ..\oraclescope-reproduced
~~~

### macOS or Linux

~~~bash
git clone https://github.com/Shahrier-Al-Tanzim/oraclescope.git
cd oraclescope
python3.11 -m venv .venv-paper
.venv-paper/bin/python -m pip install -r paper_analysis/requirements.txt
.venv-paper/bin/python paper_analysis/generate.py --output ../oraclescope-reproduced
~~~

### Check the outputs

A successful run reports the following.

~~~text
Wrote 20 CSV tables, 3 LaTeX tables, and 7 figures in PDF, SVG, and PNG.
Verified 81 primary blocks within 90 scheduled blocks.
~~~

The `--output` flag above writes to a sibling folder named `oraclescope-reproduced`. Omitting the flag writes to `paper_analysis/output/`. The generator checks scheduled blocks, route counts, token totals, and archived full-pass contrasts before rendering.

To compare your regenerated tables with the checked-in tables, run this command from the repository root. A match produces no diff.

~~~sh
git diff --no-index --ignore-cr-at-eol paper_analysis/output/tables ../oraclescope-reproduced/tables
~~~

The generated `manifest.json` records the Python and Matplotlib versions and SHA-256 hashes for each input file. Compare the input hashes with the [checked-in manifest](paper_analysis/output/manifest.json) when verifying which data produced a result. Figure files may differ at the byte level because of graphics metadata or environment differences.

## Use the figures and tables

| If you want to see | Start here |
| --- | --- |
| The four routes' success, execution, and token counts | [Main results table](paper_analysis/output/tables/main_results.tex) |
| How many assertions passed, failed the panel, or failed to execute | [Assertion outcomes](paper_analysis/output/figures/01_assertion_outcomes.pdf) |
| How large the paired differences were, with uncertainty | [Paired effects figure](paper_analysis/output/figures/02_paired_effects.pdf) · [Underlying CSV](paper_analysis/output/tables/paired_effects.csv) |
| How changing the invalid example affected results | [Panel sensitivity figure](paper_analysis/output/figures/03_candidate_panel_sensitivity.pdf) · [Sensitivity table](paper_analysis/output/tables/panel_sensitivity.tex) |
| Token use versus full-pass rate | [Tokens and quality](paper_analysis/output/figures/04_tokens_and_quality.pdf) |
| Luna and Gemini on the same task-repeat blocks | [Matched model setups](paper_analysis/output/figures/05_matched_model_setups.pdf) |
| Other diagnostics and per-task results | [Table inventory](paper_analysis/README.md#table-and-metric-inventory) |

Use vector PDF for a LaTeX manuscript, SVG for vector editing, and PNG for slide decks. The TeX table fragments use `booktabs`. The [LaTeX example](paper_analysis/README.md#figures-and-what-to-put-in-the-paper) shows how to include them.

## Repository layout

| Path | Contents |
| --- | --- |
| [paper_analysis/generate.py](paper_analysis/generate.py) | Reproduction entry point |
| [paper_analysis/README.md](paper_analysis/README.md) | Metric definitions, output inventory, and LaTeX examples |
| [paper_analysis/output/figures/](paper_analysis/output/figures) | Seven figures in three formats |
| [paper_analysis/output/tables/](paper_analysis/output/tables) | CSV and LaTeX tables |
| [reproduction_data/](reproduction_data) | Bundled Luna and Gemini verdicts and analysis summaries |
| [scripts/analyze_main_study.py](scripts/analyze_main_study.py) | Paired statistics shared with the original study analysis |
