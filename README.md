# OracleScope

OracleScope studies how language models generate test oracles for software requirements that allow more than one valid output. A test oracle checks whether an output satisfies the requirement.

The study compares direct assertion generation, requirement rewriting, and reminders to preserve valid alternatives. It measures whether the generated assertions accept valid outputs, reject invalid outputs, and remain effective when the evaluation examples change. This repository contains the reproducible Luna and Gemini analysis and the figures and tables for the paper.

- [Run instructions and metric definitions](paper_analysis/README.md)
- [Generated figures](paper_analysis/output/figures)
- [Generated tables](paper_analysis/output/tables)
- [Input checksums and output inventory](paper_analysis/output/manifest.json)

The bundled reproduction snapshot contains candidate verdict labels, stage timings, token counts, and saved analysis summaries. It omits requirements, candidate values, response text, raw answer keys, and operational logs. Running the package recreates the paper assets from saved verdicts without model calls.
