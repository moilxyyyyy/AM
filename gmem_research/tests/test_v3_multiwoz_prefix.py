from gmem.experiment.multiwoz_prefix import prefix_hash, transcript_prefix


def _dialogue():
    return [
        {"turn_idx": 0, "system_transcript": "", "transcript": "hello", "belief_state": [{"act": "inform", "slots": [["hotel-name", "secret"]]}]},
        {"turn_idx": 1, "system_transcript": "which area", "transcript": "north", "belief_state": []},
        {"turn_idx": 2, "system_transcript": "TARGET_SYSTEM_RESPONSE", "transcript": "later user", "belief_state": []},
    ]


def test_prefix_keeps_history_before_target_user_and_drops_future():
    turns = transcript_prefix(_dialogue(), 1)
    assert turns == [["user", "hello"], ["system", "which area"], ["user", "north"]]
    flat = " ".join(text for _, text in turns)
    assert "TARGET_SYSTEM_RESPONSE" not in flat
    assert "later user" not in flat
    assert "secret" not in flat


def test_changing_future_system_response_does_not_change_prefix_hash():
    base = {"previous": {}, "turns": transcript_prefix(_dialogue(), 1), "keys": ["hotel-area"]}
    changed = _dialogue()
    changed[2]["system_transcript"] = "CHANGED_FUTURE_SYSTEM"
    changed[2]["transcript"] = "CHANGED_FUTURE_USER"
    other = {"previous": {}, "turns": transcript_prefix(changed, 1), "keys": ["hotel-area"]}
    assert prefix_hash(base) == prefix_hash(other)


def test_target_user_transcript_is_in_the_prompt():
    turns = transcript_prefix(_dialogue(), 1)
    assert ["user", "north"] in turns
