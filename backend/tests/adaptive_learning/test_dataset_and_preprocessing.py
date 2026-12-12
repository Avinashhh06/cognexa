import numpy as np, pandas as pd, pytest
from sklearn.linear_model import LogisticRegression
from app.adaptive_learning import dataset as d
from app.adaptive_learning.preprocessing import FEATURE_SETS, build_pipeline, build_preprocessor, feature_columns


def test_raw_shape_and_columns():
    raw = d.load_raw()
    assert raw.shape == (480, 17) and set(d.RENAME) == set(raw.columns)


def test_clean_report_and_typos():
    df, rep = d.clean(d.load_raw())
    assert rep["missing_cells"] == 0 and rep["duplicates_found"] == 2 and len(df) == 478
    assert "KW" not in set(df.nationality) and "KuwaIT" not in set(df.place_of_birth)
    assert set(df.performance_band) == {"L", "M", "H"}


def test_clean_keeps_duplicates_when_asked():
    assert len(d.load_clean(drop_duplicates=False)) == 480


def test_missing_column_rejected():
    with pytest.raises(d.DatasetValidationError):
        d.clean(d.load_raw().drop(columns=["Class"]))


def test_missing_values_rejected():
    raw = d.load_raw(); raw.loc[0, "gender"] = None
    with pytest.raises(d.DatasetValidationError):
        d.clean(raw)


def test_out_of_range_rejected():
    raw = d.load_raw(); raw.loc[0, "raisedhands"] = 150
    with pytest.raises(d.DatasetValidationError):
        d.clean(raw)


def test_unknown_target_rejected():
    raw = d.load_raw(); raw.loc[0, "Class"] = "Z"
    with pytest.raises(d.DatasetValidationError):
        d.clean(raw)


def test_target_not_in_any_feature_set():
    for name in FEATURE_SETS:
        assert d.TARGET_COL not in feature_columns(name)


def test_production_set_has_no_demographics():
    from app.adaptive_learning.preprocessing import PRODUCTION_FEATURE_SET
    cols = feature_columns(PRODUCTION_FEATURE_SET)
    assert not {"gender", "nationality", "place_of_birth"} & set(cols)


def test_preprocessor_fit_on_train_only():
    df = d.load_clean(); tr, te = df.iloc[:300], df.iloc[300:]
    p = build_preprocessor("engagement_absence_context").fit(tr[feature_columns("engagement_absence_context")])
    scaler = p.named_transformers_["num"]
    assert np.allclose(scaler.mean_, tr[d.ENGAGEMENT_COLS].mean().values)
    assert not np.allclose(scaler.mean_, df[d.ENGAGEMENT_COLS].mean().values)
    p.transform(te[feature_columns("engagement_absence_context")])  # no error


def test_unseen_category_ignored():
    df = d.load_clean(); cols = feature_columns("engagement_absence_context")
    pipe = build_pipeline("engagement_absence_context", LogisticRegression(max_iter=1000)).fit(df[cols], df[d.TARGET_COL])
    x = df[cols].iloc[[0]].copy(); x["course"] = "Astronomy"
    assert pipe.predict(x).shape == (1,)


def test_unknown_absence_value_raises():
    df = d.load_clean(); cols = feature_columns("engagement_absence")
    pipe = build_pipeline("engagement_absence", LogisticRegression(max_iter=1000)).fit(df[cols], df[d.TARGET_COL])
    x = df[cols].iloc[[0]].copy(); x["absence_band"] = "Maybe"
    with pytest.raises(ValueError):
        pipe.predict(x)
