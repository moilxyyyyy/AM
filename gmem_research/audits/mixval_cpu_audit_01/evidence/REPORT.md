# MIXVAL CPU audit 01

historical_assessment=INCOMPLETE formal_route=null
recomputed_candidate=STOP_LEXICAL_REGRESSION
auditor_result=READY_FOR_INDEPENDENT_REVIEW

## Recomputed metrics
{
  "C_TRI": 33,
  "C_VAL": 22,
  "DUP_TRI": 8,
  "DUP_VAL": 5,
  "L_TRI": 0.22543729178290117,
  "L_VAL": 0.14563664969193843,
  "L_end_TRI": 0.22543729178290117,
  "L_end_VAL": 0.14563664969193843,
  "L_relax_TRI": 0.23699595033404097,
  "L_relax_VAL": 0.14563664969193843,
  "Q_TRI": 7,
  "Q_VAL": 22,
  "R_TRI": 91,
  "R_VAL": 67,
  "S_TRI": 14,
  "S_VAL": 30,
  "U_TRI": 79,
  "U_VAL": 59,
  "Z_TRI": 14,
  "Z_VAL": 24,
  "candidate_route": "STOP_LEXICAL_REGRESSION",
  "dC": -11,
  "dDUP": -3,
  "dL": -0.0798006420909628,
  "dL_end": -0.07980064209096277,
  "dL_relax": -0.09135930064210256,
  "dZ": 10,
  "hi": -0.02650090723372227,
  "lo": -0.13211111844997342
}

## Historical defects
Q_VAL historical 0 vs recomputed 22. dL_relax historical equals dL; independent value is -0.09135930064210256. dL_end equals dL numerically but the historical assignment is an implementation defect.

## Suite
required M/P/H pass=True; disabled/ablation pass=True; judge negatives pass=True; package negatives recorded=True.

This report does not grant historical PASS and does not authorize training.
