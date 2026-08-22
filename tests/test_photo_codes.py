from app.photo_codes import generate_photo_code, is_photo_code, legacy_photo_code


def test_generated_photo_code_uses_capture_date_and_expected_format():
    code = generate_photo_code("2026-05-15 12:34:56")

    assert code.startswith("FL-20260515-")
    assert is_photo_code(code)


def test_invalid_capture_date_falls_back_to_a_valid_current_date_code():
    assert is_photo_code(generate_photo_code("2026-99-99 00:00:00"))


def test_legacy_photo_codes_support_large_database_ids():
    assert legacy_photo_code(1) == "FL-LEGACY-000001"
    assert is_photo_code(legacy_photo_code(1_000_000))


def test_photo_code_validation_is_case_insensitive_but_strict():
    assert is_photo_code(" fl-20260515-a1b2c3 ")
    assert not is_photo_code("FL-20260515-ABC")
    assert not is_photo_code("FL-20260515-G1B2C3")
