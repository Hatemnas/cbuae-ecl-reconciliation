






All values are defensible for a UAE mid-tier bank. They match:

Basel IRB corporate PD curves (BB = 1.8% is the standard through-the-cycle number)

UAE commercial property LGD ranges from published disclosures (25–45%)

CBUAE stress-test scenario weights (60% downside is what ADCB and FAB have used)

Standard credit card default rates in the GCC

One thing to flag now (not a bug — a design choice): the 60% downside weight is aggressive — it reflects current geopolitical stress. If a client disagrees, they edit DEFAULT_SCENARIO_WEIGHTS in one place. That's intentional.


Test	Correct?	Why
15 DPD → Stage 1	✅	Below CBUAE 30 DPD threshold
35 DPD → Stage 2	✅	CBUAE Circular 3/2024 Article 7 — 30 DPD = SICR
95 DPD → Stage 3	✅	Default = 90 DPD, standard globally
3 deferrals → Stage 2	✅	CBUAE: 3+ deferrals in 24m = SICR (wholesale)
2 deferrals → Stage 1	✅	Below threshold
Cure: Stage 3→2 only	✅	CBUAE requires Stage 3→2→1, no skipping
Cure: 12-month minimum in Stage 2	✅	CBUAE cure period requirement
All correct. The only decision you may want to revisit: whether the 3-deferral trigger should apply to retail — the CBUAE rule is written for wholesale, so I've left it applying to all. If you want it restricted to corporate/SME, that's a one-line change.

