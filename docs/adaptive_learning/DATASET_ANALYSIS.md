# Dataset Analysis — xAPI-Edu-Data

Reproduce: `cd backend && python scripts/run_eda.py` → `docs/adaptive_learning/eda/` (figures + `eda_stats.json`). Every number below comes from that file.

## 1. Provenance
- File supplied by project owner: `xAPI-Edu-Data.csv` (copy in `backend/data/xapi_edu/raw/`).
- Public name: "Students' Academic Performance Dataset" (xAPI-Educational Mining), Amrieh, Hamtini & Aljarah 2016, collected from the Kalboard 360 LMS. *Source/licence/band cut-offs come from the dataset's public description and cannot be verified from the CSV itself; confirm licence before any redistribution.*
- Public benchmark, **not** COGNEXA learner data. In code its provenance is `reference_dataset`.

## 2. Shape and schema
480 rows × 17 columns (16 features + target `Class`). No student/time/topic-assessment identifiers.

| Raw column | Canonical | Type | Notes |
|---|---|---|---|
| gender | gender | cat (M 305 / F 175) | |
| NationalITy | nationality | cat, 14 values | typos: `KW`, `lebanon`, `Tunis`, `Lybia`, `venzuela` normalised |
| PlaceofBirth | place_of_birth | cat, 14 values | `KuwaIT` etc. normalised; equals nationality in 88.5 % rows |
| StageID | stage | cat (MiddleSchool 248, lowerlevel 199, HighSchool 33) | |
| GradeID | grade | cat, 10 values | determines stage (redundant) |
| SectionID | section | cat (A 283, B 167, C 30) | |
| Topic | course | cat, 12 values | **the course the learner is enrolled in, not a curriculum topic** |
| Semester | semester | F 245 / S 235 | |
| Relation | parent_relation | Father 283 / Mum 197 | |
| raisedhands | raised_hands | int 0–100 | |
| VisITedResources | visited_resources | int 0–99 | |
| AnnouncementsView | announcements_viewed | int 0–98 | |
| Discussion | discussion_participation | int 1–99 | |
| ParentAnsweringSurvey | parent_answered_survey | Yes 270 / No 210 | |
| ParentschoolSatisfaction | parent_school_satisfaction | Good 292 / Bad 188 | |
| StudentAbsenceDays | absence_band | Under-7 289 / Above-7 191 | only a 2-level band |
| Class | performance_band | **target** L 127 / M 211 / H 142 | ordinal L<M<H |

## 3. Quality
- Missing values: **0**. Exact duplicate rows: **2** (cannot tell if genuine twins or double entry because there is no ID → dropped for modelling so identical rows cannot straddle train/test; 478 remain).
- IQR outliers: none in any engagement column. Zero values: raised_hands 9, visited_resources 7, announcements_viewed 10 (plausible real inactivity, kept).
- Target imbalance mild (26.5 / 44.0 / 29.6 %).
- Rows are stored grouped (by course/grade/section), so naïve head/tail splits would be biased; all splits here are shuffled + stratified.
- Six courses have n < 30 (Spanish, Chemistry, Geology, Quran, Math, History) → no reliable per-course conclusions.

## 4. Findings
Figures: `eda/01…04*.png`.
1. **Engagement rises with band.** Mean raised_hands L 16.9 / M 48.9 / H 70.3; visited_resources 18.3 / 60.6 / 78.7; announcements 15.6 / 41.0 / 53.4; discussion 30.8 / 43.8 / 53.7. Kruskal–Wallis p < 1e‑10 for all four. Spearman with ordinal band: 0.65, 0.66, 0.55, 0.32 → discussion is the weakest signal.
2. **Absence is the strongest single association** (Cramér's V 0.685). Above‑7: L 60.7 %, M 37.2 %, H 2.1 % (4 of 191). Under‑7: L 3.8 %, M 48.4 %, H 47.8 %.
3. Engagement counters are moderately inter‑correlated (Spearman 0.34–0.69) → composite is meaningful but indicators are not independent.
4. Parent variables associate strongly (survey V 0.446, relation 0.412, satisfaction 0.378).
5. Gender association: L 13.7 % of F vs 33.8 % of M. Nationality/birthplace V ≈ 0.28. These are *descriptive associations in one school*, likely confounded; not used for decisions (see fairness).
6. Stage and section weak (V 0.086, 0.068); course V 0.217.

## 5. Leakage and validity analysis
- **Target is an outcome band** (overall grade category) recorded for the term; engagement/absence are recorded *during the same term*. Features are therefore *concurrent*, not *prior*. The model is an **estimator of the band given in-term behaviour**, not an early-warning forecast made before outcomes exist.
- No feature is a direct function of the target as far as the file shows. Absence is near‑separating (H almost never occurs with Above‑7) but is observable before term end; flagged as strong, not removed.
- No student ID → cannot group‑split. If one learner appears in several rows (e.g. one per course), CV/test scores may be optimistic by an unknown amount.
- `stage` derives from `grade`; `place_of_birth` ≈ `nationality`: redundant, one-hot of both inflates dimensionality without information.
- Single school, single term, 478 rows → results do not generalise to COGNEXA's learners without re-validation.

## 6. What the data can and cannot say
Supports: engagement profiling, relative position vs a cohort, absence‑based risk flags, an overall performance‑band estimate. **Does not** contain topic‑level scores, item responses, time series, or learner IDs → no mastery, no knowledge gaps, no trends. Those must come from COGNEXA's own assessment workflow.
