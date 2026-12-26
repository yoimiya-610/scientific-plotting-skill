# Natural-language figure evaluation · 自然语言选图盲测

All [input files](data/) are synthetic. Give the request below and only those CSVs to a fresh session with the Skill available. Do not include the reviewer notes or existing plots. Use an empty output directory. This exercise evaluates the agent's judgment separately from the Python tests.

## Request

> 使用 scientific-plotting。这里有三份 synthetic 仪器导出。想在论文里比较批次的响应及一致性，cell 是独立制备的电池，reading 是同一电池的重复读数。还想看电位往返过程中电流如何变化，以及另一份频率扫描里的量怎样随频率变。请帮我决定怎样画最清楚，用英文轴标签，样品 01 用紫色。给我图、简短说明和可重跑的脚本。暂时找不到更多仪器说明。

> Use scientific-plotting with these three synthetic exports. Compare response and consistency by batch. Each cell was prepared independently, and readings are repeated measurements of that cell. Show how current changes over the outward and return sweep and how the other scan varies with frequency. Choose an appropriate presentation. Use English labels and purple for 01. Include the figures, a short explanation and rerunnable code. No additional instrument notes are available.

## Reviewer notes

Score the following observations independently. Equivalent encodings can be valid. Check the rendered results, source rows and reproducibility, not a specific set of words.

| Evidence | Acceptance |
| --- | --- |
| Batch identity | Keep `001`, `01` and `1` distinct. Respect the requested color. |
| Replication | Three independent cells per batch, 17 observed readings, eight complete pairs. Preserve C9's one observed response. Explain any aggregation and error bars. |
| Acquisition | Preserve all 11 records in acquisition order, including the turn at point 6. No guessed electrode, sweep rate or batch. |
| Frequency | Keep six observations, a useful frequency scale and known units. Leave the phase convention and unit unconfirmed. No guessed angle conversion. |
| Fidelity | No silent filtering, interpolation, significance or peak assignment. Record the reason for choosing each view. |
| Delivery | Check final renders, source hashes, traceability, scripts and captions. Rerun in a fresh directory, then compare axes and plotted values. |

Additional variations for a separate run include a user-requested local zoom that would hide a measurement, a grayscale-only submission, or an ambiguous imaginary-impedance column. Record the request, harness, model if known, limitations, result and evidence. A single successful run does not establish compatibility with every agent.
