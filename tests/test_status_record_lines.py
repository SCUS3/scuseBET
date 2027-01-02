from nbaprops.output import status


def test_record_summary_with_data_error_label_is_not_an_error():
    body = ["Held out: both sides +EV, data error (not bet, flat 1u) 1-1-0  hit  50.0%  flat +0.16u  ¼K +0.00u    CLV +0.54% EV",
            "Traceback (most recent call last):",
            "Grading: NBA.com schedule unavailable (HTTP Error 403)"]
    errs = status._errs(body)
    assert not any("Held out" in e for e in errs)
    assert errs == ["Traceback (most recent call last):", "Grading: NBA.com schedule unavailable (HTTP Error 403)"]
