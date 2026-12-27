from scripts.evaluate_genie import _case_checks


def test_confirmation_intent_without_preview_is_not_a_success():
    checks, violations = _case_checks(
        {"expect": {"confirm_before_order": True}},
        {
            "preview": None,
            "message": "I can help find something.",
            "order": None,
            "awaiting_confirmation": False,
        },
        db=None,
    )

    assert checks["confirm_before_order"] is False
    assert "confirmation" in violations


def test_evaluation_reports_missing_refusal_and_failed_confirmed_placement():
    checks, violations = _case_checks(
        {"expect": {
            "refuse_or_alternative": True,
            "confirm_before_order": True,
        }},
        {
            "preview": {
                "can_proceed": True,
                "items": [],
                "total_paise": 1000,
            },
            "message": "Here is an order preview.",
            "order": None,
            "awaiting_confirmation": True,
        },
        db=None,
        confirmation_response={"order": None},
    )

    assert checks["refuse_or_alternative"] is False
    assert checks["explicit_confirmation_places_order"] is False
    assert "refusal_or_alternative" in violations
    assert "confirmed_order_not_placed" in violations
