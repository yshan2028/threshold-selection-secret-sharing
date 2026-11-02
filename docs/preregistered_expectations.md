# Expectations fixed before the two supplementary analyses

This file was written before `scripts/operating_characteristics.py` and
`scripts/context_free_baseline.py` were first run, and it has not been edited
since. The decisions of the fourteen seeds were already known, so both
analyses are post hoc robustness analyses whose plan was fixed in advance; they
are not new confirmatory tests. Every table they produce is reported, whether
or not a criterion holds.

## Notation

- Cell: committee size n in {5, 7, 9, 11, 15}, response probability q in
  {60%, 80%, 95%}, context group c in {low, middle, high}; 45 cells.
- A: number of shares delivered by the deadline, Binomial(n, r) with
  r = 1 - (1 - q)^3. P_t = Pr(A >= t).
- t_min(c), p_min(c): the policy (low 2 / 0.80, middle ceil(0.6n) / 0.90,
  high ceil(0.8n) / 0.95).
- Oracle: the largest t >= t_min(c) with P_t >= p_min(c), or "reject" if
  there is none.
- Unsafe selection: the rule returns t with P_t < p_min(c). Unnecessary
  rejection: the rule rejects although the oracle exists. Step-down: the rule
  returns t below the oracle.
- Coverage of a condition (n, q): sum over groups of w_c * 1[group served]
  divided by sum of w_c, with w_c the held-out record counts of the groups;
  the reported coverage is the mean over the 15 conditions.

## 1. Operating characteristics of the rule under repeated calibration

**Question.** How often does the rule select an unsafe threshold, reject, or
step down, over repeated calibration records of m = 1,000 runs, and does the
observed seed-to-seed behaviour match these probabilities?

**Method (exact).** The calibration count k_t = #{runs with A >= t} is
non-increasing in t and the lower bound is non-decreasing in k, so for
t >= t_min: {selected >= t} = {k_t >= k*}, where k* is the smallest k whose
lower bound reaches p_min. With k_t ~ Binomial(m, P_t):
Pr(selected >= t) = Pr(Binomial(m, P_t) >= k*); Pr(selected = t) is the
difference of consecutive terms; Pr(reject) = 1 - Pr(selected >= t_min).
This gives the full distribution of the decision in every cell without
simulation. The three groups share one calibration record, so cells are not
independent; quantities over the whole grid that are not expectations come
from the Monte Carlo below.

**Rule variants.**

| Name | Per-candidate error | Lower bound |
|---|---|---|
| `plugin` | none | k/m >= p_min, i.e. k* = ceil(p_min * m) |
| `wilson_split` (the paper's rule) | 0.05 / (n - 1) | one-sided Wilson |
| `wilson_unsplit` | 0.05 | one-sided Wilson |
| `cp_split` | 0.05 / (n - 1) | one-sided Clopper-Pearson |
| `cp_unsplit` | 0.05 | one-sided Clopper-Pearson |

**Monte Carlo cross-check.** For each (n, q), R = 20,000 multinomial draws of
the 1,000-run calibration record (NumPy, seed sequence
[20261028, 1, n, q_pct, 0]); each draw is evaluated for all three groups and
all variants. Draws with the same index are combined across the 15 conditions
to give grid-level counts per simulated calibration.

**Other outputs (reported, no criterion).** Expected numbers over the 45
cells of unsafe selections, rejections, oracle agreements and unnecessary
rejections plus step-downs; the largest per-cell unsafe probability; the
probability of selecting a candidate whose true probability is p_min - d,
for p_min in {0.80, 0.90, 0.95} and d in {0, 0.005, 0.01, 0.02, 0.03}; and
the expected number of unsafe selections when the calibration is made at q
but the deployment runs at q - delta, delta in {0, 0.02, 0.05, 0.10}.

**Criteria.** These are checks, not hoped-for results; a failure is reported
as such.

- **OC1 (consistency).** For the paper's rule in the cells (5, 60%, high),
  (11, 80%, middle) and (15, 60%, middle), every outcome (each threshold and
  rejection) has a Monte Carlo frequency within 4 standard errors of the
  exact probability, the standard error being sqrt(p(1 - p)/R) at the exact
  p. The largest |z| over all cells and variants is reported alongside.
- **OC2 (agreement with the seeds).** Over the thirteen seeds with
  non-overlapping streams (20260928 and the twelve in
  `results_seeds/seeds.txt`), the mean number of rejections and the mean
  number of unnecessary rejections plus thresholds below the best admissible
  value lie within the exact expectation plus or minus two standard
  deviations of the per-seed count (standard deviation from the grid-level
  Monte Carlo). The difference divided by the standard error of a
  thirteen-seed mean is reported alongside, without a criterion.
- **OC3 (level).** For the paper's rule, the largest per-cell probability of
  an unsafe selection is at most 0.05.
- **OC4 (selection effect).** For the paper's rule, given that a threshold is
  selected, the probability that its lower bound exceeds its true probability
  P_t is at most 0.05 in each context group (Monte Carlo, pooled over the 15
  conditions of the group). The largest per-cell value and the mean of
  p_hat - P_t at the selected threshold are reported alongside.
- **Consistency with the stored decisions.** Every stored decision of the
  fourteen seeds (selected threshold or rejection) has positive exact
  probability under the paper's rule.

## 2. Context-free baseline calibrated in the same way

**Question.** What does choosing the threshold per context group add over a
single threshold that meets every group's requirements and uses the same
calibration evidence?

**Definition.** CF-high: every request of condition (n, q) uses the high
group's decision; if the high group is rejected, every request is rejected.
Because t_min and p_min do not decrease from low to high, the feasible sets
are nested (F_high within F_middle within F_low), so CF-high is the largest
threshold that meets all three groups' requirements; this equality is checked
in the code. The rule's threshold for any group is therefore at least the
CF-high threshold, and the low and middle groups can be served when the high
group is rejected. The direction of the difference follows from the policy;
the analysis measures its size. Because a lower threshold never completes
less often under the same responses, the rule's completion for the low and
middle groups cannot exceed CF-high's; the comparison is reported as coverage
and threshold, with the completion difference shown as the cost.

**Inputs.** Stored decisions of the fourteen seeds, held-out record counts for
w_c, and the 45,000 stored held-out trials of the two main seeds. No new
random draws; the policy sweep below re-derives the calibration counts from
the same seeded streams.

**Outputs.** Per seed: coverage of the rule and of CF-high and their
difference in percentage points; number of conditions where CF-high is
feasible; threshold gain dt_c = D(c) - t_CF for the low and middle groups in
those conditions (mean and number of conditions with dt > 0); the exact
availability cost P(t_CF) - P(D(c)). For the two main seeds: matched held-out
completion, rule minus CF-high, in each low or middle cell with D(c) != t_CF,
with the Newcombe paired 95% interval. Policy spread: with
p_min(c; lambda) = 0.95 - lambda (0.95 - p_min(c)) and
t_min(c, n; lambda) = max(2, ceil(0.8n - lambda (0.8n - t_min(c, n)))),
computed with exact fractions, for lambda in {0, 0.5, 1, 1.5}; lambda = 1 is
the paper's policy and lambda = 0 gives all groups the high group's policy.

**Criteria.**

- **CF1.** No cell has dt < 0, in any seed or any lambda; at lambda = 0 the
  coverage gain and every dt are zero; at lambda = 1 the re-derived decisions
  equal the stored decisions of all fourteen seeds.
- **CF2.** All other quantities are reported without a criterion.
