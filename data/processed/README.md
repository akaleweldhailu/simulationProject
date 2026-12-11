# Processed Data Artifacts

`fitted_distributions.csv` contains the Chapter 3 distribution-fitting and goodness-of-fit diagnostics (`expon`, `erlang`, `weibull_min`, `lognorm`, `triang`; Kolmogorov-Smirnov, Chi-square, Anderson-Darling, and AIC) generated from `../fab_observations.csv` via:

```python
from src.input_modeling import save_fitted_report
save_fitted_report("data/fab_observations.csv", "data/processed/fitted_distributions.csv")
```

Note: `run_all.py` writes a fresh copy to `outputs/fitted_distributions.csv` during every full or quick pipeline run.
