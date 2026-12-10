# CLAUDE.md

A Painter agent and a Critic agent, built with Google ADK, take turns drawing "a lighthouse by the sea at dusk" on a 200x200 canvas (AI Engineering Assignment 3). The brief is in `assignment_3.md`, which is local only and gitignored. The work is tracked as the OpenSpec change `add-painter-critic-agents` (`openspec/changes/add-painter-critic-agents/`), whose `tasks.md` is the source of truth for progress.

## Commands

```bash
.venv/Scripts/python test_canvas.py     # offline, 9 tests
.venv/Scripts/python test_agents.py     # offline, 9 tests (sets dummy env vars itself)
.venv/Scripts/python main.py            # full run: needs VPN and .env; about 4 min per round
# Short live test without editing code (set max_iterations at runtime):
.venv/Scripts/python -W ignore -c "import asyncio, main; main.agents.root_agent.max_iterations = 3; asyncio.run(main.main())"
openspec instructions apply --change add-painter-critic-agents --json   # task progress
```

- Run live tests in the background (`run_in_background`). A full run can take up to 2 hours.
- The venv uses Python 3.14.2. The pinned `google-adk==2.14.1` and `litellm==1.109.1` install and work on it.
- `.env` variables, matching `.env.example`: `LEHMUS_API_KEY` and `MODEL` are required, `LEHMUS_BASE_URL` is optional. Never read, print or commit `.env`.
- Each `main.py` run deletes the old `output/round_*.png` files and overwrites `output/conversation_log.txt`.

## Architecture

- `canvas.py`: a module-level Pillow 200x200 image with 4 tools (`draw_rectangle`, `draw_ellipse`, `draw_line`, `draw_polygon`). Tools return `{"status": "ok"|"error"}`, validate `#rrggbb` colors and clip coordinates. Their docstrings become the tool descriptions the model sees.
- `agents.py`: `root_agent = LoopAgent([painter, critic], max_iterations=30)`.
  - Both agents use `include_contents="none"`. Earlier rounds reach them only through `state["history"]` (last `HISTORY_N=3` rounds) and the canvas image.
  - Painter: `output_key="painter_summary"`. Its `before_model_callback=show_canvas` attaches the PNG to every model call. Its `after_agent_callback` increments `state["round"]` and saves `output/round_NNN.png`.
  - Critic: `output_key="critique"`, `tools=[exit_loop]`. Its `before_model_callback=critic_view` removes the Painter's current-round reply and then attaches the image. Its `after_agent_callback=save_history` calls `record_round()`.
  - Both instructions are provider functions (`painter_instruction` / `critic_instruction`) that include `RUBRIC` and `format_history()`.
  - The Critic writes a `SCORES: tower= rocks= lamp= beam= sea= sky=` line (each 0–2) and calls `exit_loop` itself when every element is 2, or when scores have plateaued for 2 rounds with every element at least 1. There is deliberately no minimum round count (user decision). The Painter ends each turn with an `ELEMENTS:` coordinate map.
- `main.py`: loads `.env` and fails fast on missing variables before importing `agents`, which reads env at import time. It makes one `runner.run_async` call (no Python loop over rounds, which the brief requires) and logs `[round N] author: ...` lines to the console and the log file.

## ADK 2.14.1 behavior verified here

- With `include_contents="none"`, an agent keeps its own current-turn tool calls, and its turn starts at the *other* agent's last reply. That reply arrives as a user-role "For context: ..." message, which is why `critic_view` filters it out (it keeps model-role contents and `function_response` parts).
- Instructions given as provider functions skip `{var}` templating, so braces in critiques are safe.
- When writing to `state`, assign a new list (`state["history"] = [...]`); changing it in place isn't recorded.
- LiteLLM converts `types.Part(inline_data=...)` into an OpenAI `image_url` data URI.

## Status (2026-12-10)

Tasks 1–4.5 are done (13/16). Remaining: 5.1 full run, 5.2 README (drafted, observations section still empty, and the user has edited it, so read it before changing), 5.3 final check.

**Open decision, ask the user before 5.1:** with the strict rubric the Critic stops after round 2, and the stop is legitimate. Either add detail elements to the rubric (gallery railing, windows or door, beam reflection on the water, foam at the rocks, stars or moon) to get more rounds of visible improvement, or do the full run as it is. Any rubric change goes into spec, design and tasks first, then `RUBRIC` in `agents.py` and `test_agents.py`.

Evidence for the README observations:
- 10-round trial with the original loose criteria: the Critic never stopped, asked for the sky fix 5 times, and the Painter painted over its own tower in round 5. Saved in `history_trial_run/run1_*` (gitignored).
- Smoke test with the first rubric: stopped at round 2. The Critic had read the Painter's summary, which led to `critic_view`.
- Smoke test with the strict rubric: round 1 scored tower 1, rocks 0, lamp 2, beam 2, sea 1, sky 2; round 2 scored all 2s and stopped. Saved in `history_trial_run/run2_*`. The first smoke test's images were overwritten and are gone; only its scores are recorded here.
