# survey-stats

Clean a survey export, weight it to known population margins, and produce weighted banner tables with
column significance letters. Output is an xlsx banner book, CSV and JSON files, and a self-contained HTML
report. Runtime is the Python standard library only; openpyxl is an optional extra for xlsx in and out.
Every statistic (chi-square distribution, z tests, Cronbach's alpha, raking) is implemented here and checked
against scipy in the test suite.

![Overview of the HTML report](docs/report-overview.png)

**All data in this repository is synthetic.** The `generate` command invents a customer survey with planted
problems and planted group differences. The same author wrote the generator and the tool, so the evaluation
below shows that the tool finds what was planted the way it was planted. It is not evidence of performance
on real fieldwork data.

## What it does

| Step | What happens |
|---|---|
| Read | CSV or xlsx export, one row per respondent, wide format. Codebook in TOML (full spec) or CSV (variables only, plus a settings TOML). |
| Parse | Single choice, Likert, numeric, open text, and multi-select stored either as one 0/1 column per option or as one delimited column. Missing codes become missing. Recodes (bins or code maps) and nets such as "Top 2 box". |
| Clean | Flags speeders, straightliners on grids, duplicate respondents (repeated id or identical answers), attention-check failures. Out-of-range values are set to missing and logged. Every flag has a reason. Rows are never dropped: excluded rows stay in `respondents.csv`. |
| Scales | Reverse coding, scale scores, Cronbach's alpha, corrected item-total correlations, alpha if item deleted. |
| Weight | Raking (iterative proportional fitting) to population margins, convergence report, optional trimming, Kish effective sample size and design effect. |
| Tabulate | Banner tables: weighted column percentages and counts, unweighted, weighted and effective bases, sig letters, means with standard errors, a chi-square test per banner, low-base warnings. Multi-select percentages are of respondents, not of mentions. |
| Open text | Normalization and keyword theme counts from your dictionary (no ML), with example quotes. |
| Report | xlsx banner book (one sheet per stub), CSV, JSON, and a frosted-glass HTML report with inline SVG charts, light and dark. |

## Install

```
pip install -e .            # stdlib only
pip install -e ".[xlsx]"    # adds openpyxl for xlsx input and the banner book
pip install -e ".[dev]"     # pytest, ruff, openpyxl, scipy (scipy is used only in tests)
```

Python 3.11 or newer.

## Quick start

```
survey-stats generate --out synthetic --n 1500 --seed 1
survey-stats run --data synthetic/responses.csv --codebook synthetic/codebook.toml \
    --themes synthetic/themes.toml --out out
survey-stats eval --seeds 1 2 3
```

`run` options: `--formats html,xlsx,csv,json` (default all), `--banner gender,region` to override the codebook
banner, `--no-weight` to skip raking, `--settings settings.toml` to add survey, cleaning, weighting and banner
sections to a CSV codebook. Exit code 0 on success, 1 on a codebook or input error, 2 if raking did not
converge.

Outputs in `out/`:

| File | Content |
|---|---|
| `report.html` | Self-contained report: overview, cleaning, weighting, tables, scales, open text, method. No network requests. |
| `banner_book.xlsx` | Summary, cleaning log, weighting margins, one sheet per stub with letters under each percentage, open-text themes. |
| `banner_tables.csv` | Long format: one line per stub, row and column with bases, counts, percent, mean, se, letters. |
| `chi_square.csv` | Chi-square per stub and banner. |
| `cleaning_log.csv` | Every flag and every out-of-range value with its reason. |
| `respondents.csv` | Every input row: included or not, flags, reasons, weight, scale scores. |
| `weighting_margins.csv`, `scales.csv`, `text_themes.csv` | Margin fit, item statistics, theme counts with quotes. |
| `results.json` | Everything above in one strict JSON document. |

Every CSV passes through a formula-injection guard: text that starts with `=`, `+`, `-`, `@`, tab or carriage
return gets a leading apostrophe, while real numbers such as `-3` stay numeric. Outputs name input files by
file name only, never by absolute path.

## Codebook

TOML is the full format. A shortened example (gender, age, attn and sat_1 to sat_3 are declared the same
way as the variables shown):

```toml
[survey]
title = "Customer survey"
id = "resp_id"
duration = "duration_sec"

[cleaning]
speeder_ratio = 0.4            # flag completion time under 0.4 x median
straightline_min_items = 5     # grid answered identically on at least this many items
exclude = ["speeder", "straightline", "duplicate", "attention"]

[[attention_checks]]
variable = "attn"
pass = [4]

[weighting]
tol = 1e-7
trim = [0.3, 3.0]              # caps relative to the mean weight
[weighting.targets.gender]
"1" = 0.49
"2" = 0.51

[banner]
columns = ["gender", "age_group"]
alpha = 0.05
low_base = 30

[[recodes]]
name = "age_group"
source = "age"
bins = [[18, 34, 1], [35, 54, 2], [55, 120, 3]]
values = { "1" = "18-34", "2" = "35-54", "3" = "55+" }

[[scales]]
name = "sat_index"
items = ["sat_1", "sat_2", "sat_3", "sat_4"]

[[variables]]
name = "q1"
label = "Overall satisfaction"
type = "likert"
values = { "1" = "Very dissatisfied", "2" = "Dissatisfied", "3" = "Neutral", "4" = "Satisfied", "5" = "Very satisfied", "99" = "Don't know" }
missing = [99]
nets = [{ label = "Top 2 box", codes = [4, 5] }]

[[variables]]
name = "sat_4"
type = "likert"
grid = "sat"                   # grid membership drives the straightlining check
reverse = true
min = 1
max = 5

[[variables]]
name = "channels"
type = "multi"
columns = ["ch_1", "ch_2", "ch_3"]   # one 0/1 column per option
options = ["Email", "Text", "App"]

[[variables]]
name = "features"
type = "multi"
column = "features"                  # one delimited column, e.g. "1;3"
delimiter = ";"
values = { "1" = "Alerts", "2" = "Points", "3" = "Returns" }
```

Types: `single`, `likert`, `multi`, `numeric` (with `min` and `max`), `text`. The generated
`synthetic/codebook.toml` is a complete working example. A CSV codebook has the columns
`name,label,type,column,columns,options,delimiter,values,missing,min,max,reverse,grid,nets`, with lists split
by `|` (`1=Man|2=Woman`) and nets as `Top 2 box=4,5;Bottom 2 box=1,2`.

Theme dictionary for open text:

```toml
[themes]
Price = ["price", "expensive", "cost*"]   # trailing * matches word starts
Delivery = ["deliver*", "shipping", "arrived late"]   # spaces match the exact phrase
```

## Formulas

Weights are scaled to mean 1. For a column base with weights w:

| Quantity | Formula |
|---|---|
| Effective base (Kish) | n_eff = (sum w)^2 / sum w^2 |
| Design effect (Kish) | deff = n / n_eff |
| Column percent | p = sum of w in the row / sum of w in the column base |
| Column % test | p = (p1 n1 + p2 n2) / (n1 + n2); z = (p1 - p2) / sqrt(p (1 - p) (1/n1 + 1/n2)), with n1, n2 the effective bases |
| Weighted mean | m = sum w x / sum w |
| Standard error | s^2 = [sum w (x - m)^2 / sum w] * n_eff / (n_eff - 1); se = s / sqrt(n_eff) |
| Mean test | z = (m1 - m2) / sqrt(se1^2 + se2^2) |
| Chi-square | Pearson on the weighted stub-by-banner table rescaled so its total equals n_eff; df = (r - 1)(c - 1) after dropping empty rows and columns |
| Cronbach's alpha | k / (k - 1) * (1 - sum of item variances / variance of the total) |
| Reverse coding | x' = min + max - x |
| Raking | for each margin in turn, multiply weights in category c by target_c * total / current_c; repeat until the largest absolute gap between weighted and target share is below `tol` |

A two-sided p below alpha puts the letter of the lower column into the cell of the higher column. Columns are
compared only with other columns of the same banner variable. With unit weights the column % test is the
ordinary pooled two-proportion z test, and z^2 equals the uncorrected 2x2 Pearson chi-square (a test checks
this against scipy).

### Read sig letters with care (multiple comparisons)

Every pair of columns in every row is tested at the same alpha with no correction. A table with 8 rows and a
4-column region banner runs 48 pairwise tests; at alpha 0.05 you should expect two or three letters even if
nothing differs. The evaluation below shows exactly this: about 5% of truly null comparisons got a letter.
Treat a single letter as a lead, look for letters that repeat across related rows and agree with the table's
chi-square test, and use a stricter alpha (`[banner] alpha = 0.01`) when you scan many tables.

## Verification against scipy and hand calculations

`pytest` runs 150 tests. The statistics checks use scipy only as an independent reference:

| Routine | Checked against |
|---|---|
| chi-square survival function (own incomplete gamma) | `scipy.stats.chi2.sf` on a 64-point grid of statistic and df, relative error under 1e-9 |
| Pearson chi-square test | `scipy.stats.chi2_contingency(correction=False)` on 40 random tables, plus empty-row handling |
| Two-proportion z test | hand calculation (z = 1.42134 for 50% vs 40%, n = 100 each) and z^2 equal to scipy's 2x2 chi-square on 25 random tables |
| Weighted mean and se | `scipy.stats.sem` with unit weights, and the written formula with unequal weights |
| Pearson r and item-total correlation | `scipy.stats.pearsonr` |
| Cronbach's alpha | the covariance form k/(k-1)(1 - trace(C)/sum(C)) via numpy, and a 4-by-3 hand example (alpha = 0.9375) |
| Raking | an independent table-based IPF in numpy (weights match per respondent to 1e-7), a one-margin closed form, and a Kish deff hand example (n_eff = 64 of 100) |
| Banner chi-square | scipy on the same table, unweighted and with the n_eff rescaling |
| Effective-base sig test | a case where variable weights shrink the base from 100 to about 18 and remove a letter that unit weights produce |

## Evaluation on synthetic data

`survey-stats eval --seeds 1 2 3` generates three surveys of 1,500 unique respondents (plus 2% planted
duplicates), runs the full pipeline and scores it against the planted truth.

What is planted: 5% speeders who finish in 0.15 to 0.5 times the median time and answer at random, 4%
straightliners on a five-item grid that includes a reverse-coded item, 3% attention-check failures, 2% exact
duplicates under new ids, 1% out-of-range and 3% "don't know" codes. The sample is skewed against the
population on gender, age and region. Real differences: brand choice by gender (up to 15 points), overall
satisfaction by age (up to 15 points on top 2 box), contact channels by region (25 and 10 points), spend by
gender (20 dollars). Everything else is a true null.

Cleaning flags against planted respondents:

| seed | check | TP | FP | FN | precision | recall |
|---|---|---|---|---|---|---|
| 1 | speeder | 56 | 10 | 20 | 0.848 | 0.737 |
| 1 | straightline | 59 | 21 | 0 | 0.738 | 1.000 |
| 1 | duplicate | 30 | 0 | 0 | 1.000 | 1.000 |
| 1 | attention | 40 | 55 | 0 | 0.421 | 1.000 |
| 1 | any (excluded) | 198 | 29 | 7 | 0.872 | 0.966 |
| 2 | speeder | 33 | 5 | 20 | 0.868 | 0.623 |
| 2 | straightline | 68 | 15 | 0 | 0.819 | 1.000 |
| 2 | duplicate | 30 | 0 | 0 | 1.000 | 1.000 |
| 2 | attention | 38 | 41 | 0 | 0.481 | 1.000 |
| 2 | any (excluded) | 185 | 17 | 4 | 0.916 | 0.979 |
| 3 | speeder | 57 | 2 | 15 | 0.966 | 0.792 |
| 3 | straightline | 57 | 19 | 0 | 0.750 | 1.000 |
| 3 | duplicate | 30 | 0 | 0 | 1.000 | 1.000 |
| 3 | attention | 35 | 58 | 0 | 0.376 | 1.000 |
| 3 | any (excluded) | 192 | 21 | 2 | 0.901 | 0.990 |

How to read it:

- Speeder recall is about 0.7 by design: planted speeders range up to 0.5x the median and the rule flags under
  0.4x, so the slower ones pass. Lowering the ratio trades recall for false positives among slow readers.
- Straightline false positives are honest respondents who answered "Neutral" to all five items. The rule
  cannot tell them apart from a straightliner; the reverse-coded item only helps for agree or disagree
  patterns.
- Attention "false positives" are mostly planted speeders who answer at random and fail the attention item
  too. They are bad respondents, just labeled under another check, which is why the combined row has
  precision near 0.9.

Significance letters against planted differences, all seeds pooled (each test is one row, one banner pair):

| row type | true difference | tests | letters | letter rate | right direction | wrong direction |
|---|---|---|---|---|---|---|
| column % | null (true diff 0) | 513 | 24 | 0.047 | - | - |
| column % | small (0 to 0.05] | 48 | 18 | 0.375 | 18 | 0 |
| column % | medium (0.05 to 0.10] | 24 | 22 | 0.917 | 22 | 0 |
| column % | large (over 0.10) | 15 | 15 | 1.000 | 15 | 0 |
| mean | null (true diff 0) | 48 | 3 | 0.062 | - | - |
| mean | non-zero | 12 | 10 | 0.833 | 10 | 0 |

The null rate of 4.7% sits at the nominal 5%, which is the multiple-comparisons caveat in numbers: 24 letters
on comparisons where nothing differs. Small differences of 5 points or less are found about a third of the
time at these base sizes. Raking gave design effects of 1.19 to 1.20 and Cronbach's alpha of 0.86 to 0.88 on
the five-item scale (0.37 on seed 1 if the negatively worded item is not reversed).

## Screenshots

Captured with headless Edge from a report built on the seed-1 synthetic survey.

| | |
|---|---|
| ![Banner tables](docs/report-tables.png) | ![Banner tables, dark](docs/report-tables-dark.png) |
| ![Cleaning](docs/report-cleaning.png) | ![Weighting](docs/report-weighting.png) |

## Limits

- Significance tests treat weights as fixed and use the Kish effective base. That is a first-order design
  adjustment; it ignores clustering, stratification and the variance added by estimating the weights.
- The chi-square rescaling to n_eff is a simple design correction, not a Rao-Scott test. The note on each test
  warns when more than 20% of expected counts are below 5.
- No multiplicity correction is applied to sig letters (see above). Overlapping banner columns (for example a
  multi-select banner) are not supported; banner variables must be single choice.
- Trim-and-rake alternates clipping and raking. When the caps conflict with the margins, the margins win and the
  report says the caps were not met, with the final maximum weight.
- Respondents with a missing value on a raking variable keep their weight for that margin; the margin is fitted
  among those who answered.
- Theme coding is keyword matching. It misses synonyms and negation ("not expensive" counts as Price). Read the
  quotes before trusting a count.
- Straightlining is judged on grids declared in the codebook; a respondent who answers "Neutral" everywhere is
  flagged even if sincere.
- Cronbach's alpha uses unweighted complete cases.

## Development

```
py -3.14 -m pytest -q -p no:warnings -p no:anyio
py -3.14 -m ruff check .
```

CI runs ruff and pytest on Ubuntu and Windows with Python 3.11 and 3.14. Tests write only to pytest's temporary
directories.

## Related projects

- [cohort-lab](https://github.com/chasebuilds/cohort-lab): cohort retention analysis
- [sheet2sql](https://github.com/chasebuilds/sheet2sql): spreadsheet to SQL loader
- [ab-stats](https://github.com/chasebuilds/ab-stats): A/B test analyzer with SRM gate, CUPED and sequential looks
- [nps-text](https://github.com/chasebuilds/nps-text): NPS and survey comment analyzer

## License

MIT, see [LICENSE](LICENSE).
