from backend.services import transaction_service


def test_daily_activity_counts_real_transaction_dates(monkeypatch):
    monkeypatch.setattr(transaction_service, "read_csv_rows", lambda sim_id, filename: [
        {"timestamp": "2026-11-14T09:00:00Z"},
        {"timestamp": "2026-11-14T12:00:00Z"},
        {"timestamp": "2026-11-13T20:00:00Z"},
        {"timestamp": ""},
    ])

    activity = transaction_service.get_daily_activity("SIM_TEST")

    assert activity == {
        "days": [
            {"date": "2026-11-13", "count": 1},
            {"date": "2026-11-14", "count": 2},
        ],
        "total": 3,
    }
