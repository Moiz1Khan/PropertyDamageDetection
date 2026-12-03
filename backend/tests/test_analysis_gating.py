from app.services.analysis import MARKET_DATA_ONLY_NOTICE, deal_metrics_available_from_photos


def test_deal_metrics_require_assessed_photo():
    assert not deal_metrics_available_from_photos([], [])
    assert not deal_metrics_available_from_photos(
        ["/u/1.jpg"],
        [{"status": "not_property"}, {"status": "missing"}],
    )
    assert deal_metrics_available_from_photos(
        ["/u/1.jpg"],
        [{"status": "assessed"}],
    )


def test_market_notice_copy_mentions_condition():
    assert "condition" in MARKET_DATA_ONLY_NOTICE.lower()
    assert "address" in MARKET_DATA_ONLY_NOTICE.lower()