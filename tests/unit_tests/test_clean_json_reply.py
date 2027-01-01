from asksheet.llm.util import clean_json_reply

JSON = '{"response": {"send_to": "User", "message": "hi"}}'


def test_plain_json_is_unchanged():
    assert clean_json_reply(JSON) == JSON


def test_think_block_is_removed():
    assert clean_json_reply("<think>\nLet me plan.\n</think>\n" + JSON) == JSON


def test_code_fence_is_removed():
    assert clean_json_reply("```json\n" + JSON + "\n```") == JSON


def test_words_around_json_are_removed():
    assert clean_json_reply("Here is my answer:\n" + JSON + "\nHope this helps!") == JSON


def test_everything_together():
    text = "<think>hmm {not json}</think>\nSure!\n```json\n" + JSON + "\n```"
    assert clean_json_reply(text) == JSON


def test_not_json_keeps_text_without_reasoning():
    assert clean_json_reply("<think>x</think>Just words") == "Just words"


def test_cut_off_reasoning_gives_empty_text():
    assert clean_json_reply("<think>I ran out of tokens while thin") == ""
