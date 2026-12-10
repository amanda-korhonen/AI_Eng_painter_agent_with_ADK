"""Offline checks for the shared history and agent instructions. Run: python test_agents.py"""
import os
from types import SimpleNamespace

os.environ.setdefault("MODEL", "dummy")
os.environ.setdefault("LEHMUS_API_KEY", "dummy")

import agents  # noqa: E402


def run_rounds(state, rounds):
    for r in rounds:
        state["round"] = r
        state["painter_summary"] = f"summary {r}\nELEMENTS: TOWER x9{r}"
        state["critique"] = f"SCORES: tower={r % 3} cap=2 window=1 rocks=1 lamp=2 beam=2 sea=1 sky=1\nWHAT WORKS WELL:\n- r{r}"
        agents.record_round(state)


def test_history_keeps_last_three():
    state = {}
    run_rounds(state, [1, 2, 3, 4])
    assert [h["round"] for h in state["history"]] == [2, 3, 4]
    assert state["history"][-1]["scores"] == "tower=1 cap=2 window=1 rocks=1 lamp=2 beam=2 sea=1 sky=1"
    assert "ELEMENTS:" in state["history"][-1]["painter_summary"]


def test_missing_scores_line():
    state = {"round": 1, "painter_summary": "s", "critique": "looks nice"}
    agents.record_round(state)
    assert state["history"][0]["scores"] == "(none given)"


def test_record_assigns_new_list():
    state = {"history": []}
    original = state["history"]
    run_rounds(state, [1])
    assert state["history"] is not original  # ADK only tracks assignments, not in-place mutation


def test_empty_history_text():
    assert agents.format_history({}) == "No history yet."


def test_instructions_round_one():
    ctx = SimpleNamespace(state={})
    p, c = agents.painter_instruction(ctx), agents.critic_instruction(ctx)
    for text in (p, c):
        assert "No history yet." in text
        assert "Bands COUNT as a gradient" in text
    assert "round 1 of at most 30" in p
    assert "ELEMENTS:" in p


def test_instructions_include_only_last_three():
    state = {}
    run_rounds(state, [1, 2, 3, 4, 5])
    state["round"] = 5
    ctx = SimpleNamespace(state=state)
    p, c = agents.painter_instruction(ctx), agents.critic_instruction(ctx)
    for text in (p, c):
        assert "--- Round 3 ---" in text and "--- Round 5 ---" in text
        assert "--- Round 2 ---" not in text
        assert text.index("--- Round 3 ---") < text.index("--- Round 5 ---")  # oldest first
        assert "The current image is the truth" in text
    assert "round 6 of at most 30" in p
    assert "exit_loop" in c and "plateau" in c and "SCORES:" in c
    assert "ELEMENTS: TOWER x95" in p and "ELEMENTS: TOWER" not in c  # Critic sees no coordinate lists
    assert "summary 5" in c


def test_strict_rubric():
    r = agents.RUBRIC
    assert "at least 4 distinct color bands" in r and "3 bands is a 1" in r
    assert "at least 6 wave or foam marks" in r
    assert "lantern cap" in r and "starts at the lamp" in r
    assert "smooth ovals or circles are not irregular" in r
    assert "translucent" not in r
    assert "- cap:" in r and "- window:" in r and "clearly bigger than the lamp" in r
    assert "tower=<0-2> cap=<0-2> window=<0-2>" in agents.critic_instruction(SimpleNamespace(state={}))


def test_critic_view_hides_painter_summary():
    from google.adk.models.llm_request import LlmRequest
    from google.genai import types

    req = LlmRequest(contents=[
        types.Content(role="user", parts=[types.Part(text="For context: [painter] said: the rocks are now jagged")]),
        types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(name="exit_loop", args={}))]),
        types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(name="exit_loop", response={}))]),
    ])
    agents.critic_view(None, req)
    texts = [p.text for c in req.contents for p in (c.parts or []) if p.text]
    assert not any("jagged" in t for t in texts)
    assert req.contents[0].parts[0].function_call.name == "exit_loop"
    assert req.contents[1].parts[0].function_response.name == "exit_loop"
    images = [p for c in req.contents for p in (c.parts or []) if p.inline_data]
    assert len(images) == 1 and images[0].inline_data.mime_type == "image/png"


def test_agent_wiring():
    assert agents.critic.before_model_callback is agents.critic_view
    assert agents.painter.before_model_callback is agents.show_canvas
    assert agents.painter.output_key == "painter_summary"
    assert agents.critic.output_key == "critique"
    assert agents.critic.after_agent_callback is agents.save_history
    assert [a.name for a in agents.root_agent.sub_agents] == ["painter", "critic"]
    assert agents.root_agent.max_iterations == 30


if __name__ == "__main__":
    tests = [f for name, f in sorted(globals().items()) if name.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} agent tests passed")
