# CLAUDE.md

A Painter agent and a Critic agent, built with Google ADK, take turns drawing "a lighthouse by the sea at dusk" on a 200x200 canvas (AI Engineering Assignment 3). The brief is in `assignment_3.md`, which is local only and gitignored. The work is tracked as the OpenSpec change `add-painter-critic-agents` (`openspec/changes/add-painter-critic-agents/`), whose `tasks.md` is the source of truth for progress.

## Commands

```bash
.venv/Scripts/python test_canvas.py     # offline, 12 tests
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

- `canvas.py`: a module-level Pillow 200x200 image with 4 tools (`draw_rectangle`, `draw_ellipse`, `draw_line`, `draw_polygon`). Tools return `{"status": "ok"|"error"}`, accept `#rrggbb` or `#rrggbbaa` colors (alpha blends via `ImageDraw.Draw(img, "RGBA")`, surrounding quotes are stripped) and clip coordinates. Their docstrings become the tool descriptions the model sees.
- `agents.py`: `root_agent = LoopAgent([painter, critic], max_iterations=30)`.
  - Both agents use `include_contents="none"`. Earlier rounds reach them only through `state["history"]` (last `HISTORY_N=3` rounds) and the canvas image.
  - Painter: `output_key="painter_summary"`. Its `before_model_callback=show_canvas` attaches the PNG to every model call. Its `after_agent_callback` increments `state["round"]` and saves `output/round_NNN.png`.
  - Critic: `output_key="critique"`, `tools=[exit_loop]`. Its `before_model_callback=critic_view` removes the Painter's current-round reply and then attaches the image. Its `after_agent_callback=save_history` calls `record_round()`.
  - Both instructions are provider functions (`painter_instruction` / `critic_instruction`) that include `RUBRIC` and `format_history()`. The Critic calls `format_history(state, with_elements=False)`, which drops the Painter's `ELEMENTS:` lines so it judges positions from the image only.
  - The Critic writes a `SCORES: tower= cap= window= rocks= lamp= beam= sea= sky=` line (each 0–2) and calls `exit_loop` itself when every element is 2, or when scores have plateaued for 2 rounds with every element at least 1. There is deliberately no minimum round count (user decision). The Painter ends each turn with an `ELEMENTS:` coordinate map.
- `main.py`: loads `.env` and fails fast on missing variables before importing `agents`, which reads env at import time. It makes one `runner.run_async` call (no Python loop over rounds, which the brief requires) and logs `[round N] author: ...` lines to the console and the log file.

## ADK 2.14.1 behavior verified here

- With `include_contents="none"`, an agent keeps its own current-turn tool calls, and its turn starts at the *other* agent's last reply. That reply arrives as a user-role "For context: ..." message, which is why `critic_view` filters it out (it keeps model-role contents and `function_response` parts).
- Instructions given as provider functions skip `{var}` templating, so braces in critiques are safe.
- When writing to `state`, assign a new list (`state["history"] = [...]`); changing it in place isn't recorded.
- LiteLLM converts `types.Part(inline_data=...)` into an OpenAI `image_url` data URI.

## Status (2026-12-10)

All 23 tasks are done (`openspec instructions apply` reports `all_done`). The final run is `run9`: it stopped by itself at round 2 with all 2s and is the deliverable in `output/` (2 round images plus the log). The README is complete, including the rubric/history sections and observations; the user has edited it, so read it before changing. Not done yet: committing the work and archiving the change.

Rubric decisions since the first full run (user decisions): rocks must be jagged polygons, and smooth ovals score 1. The beam stays "a yellow wedge"; a translucent-beam rule was tried in `run7` and rolled back. The open cap question is closed: the cap was accepted as it is. Any rubric change goes into spec, design and tasks first, then `RUBRIC` in `agents.py` and `test_agents.py`. Save `output/` into `history_trial_run/runN_*` before each live run, because a run deletes it.

Evidence for the README observations:
- 10-round trial with the original loose criteria: the Critic never stopped, asked for the sky fix 5 times, and the Painter painted over its own tower in round 5. Saved in `history_trial_run/run1_*` (gitignored).
- Smoke test with the first rubric: stopped at round 2. The Critic had read the Painter's summary, which led to `critic_view`.
- Smoke test with the strict rubric: round 1 scored tower 1, rocks 0, lamp 2, beam 2, sea 1, sky 2; round 2 scored all 2s and stopped. Saved in `history_trial_run/run2_*`. The first smoke test's images were overwritten and are gone; only its scores are recorded here.
- Color errors: the trial logs had 49 rejected colors, none a wrong hex value. They were quoted strings (`'"#FFFFFF"'`) or 8-digit alpha colors. After 2.3 there were zero rejections and the Painter used alpha on its own (faint beam, translucent foam), which led to an olive-looking beam over the dark sky.
- `run3_*`: smoke test after 2.3, 6 elements, stopped at round 3 with all 2s.
- `run4_*`: first full run, 6 elements, stopped at round 3. In round 2 the Painter redrew the tower and lost the lamp and the dark cap. The lamp (its own element) scored 0 and came back; the cap (a clause in `tower`) was passed with tower=2 and never came back. This motivated separate `cap`/`window` elements.
- `run5_*`: 8 elements, stopped at round 2. The window worked, but the "cap" was a dark box only as tall as the lamp, nothing dark above it, and the Critic scored cap 2 (its history held `CAP x88-112 y50-60`). This motivated the bigger-cap rule and the coordinate-free Critic history.
- `run6_*`: bigger-cap rule and coordinate-free history, stopped at round 3 with all 2s. The cap is a 28x12 dark housing with the lamp drawn on it; it passes but is small. Its rocks were 3 stacked ellipses scored 2, which motivated the jagged-polygon rocks rule.
- `run7_*`: translucent-beam rule, 3-round smoke test. The Painter fixed the beam by stacking translucent wedges (`#ffff0044`, `#ffff0044`, `#ffff0066`), which became an opaque olive wedge stuck at beam=1. Rolled back to "a yellow wedge".
- `run8_*`: smoke test after the rollback, no stop in 3 rounds (tower stayed at 1). Rocks were jagged polygons from round 1; the beam was a stacked, muted yellow scored 2.
- `run9_*`: final run, also in `output/`. Round 1: rocks 1 (one block), sea 1, everything else 2; round 2 all 2s, then `exit_loop`. The beam was drawn once as `#ffff0044` and looks olive-grey, yet the Critic scored it 2 (in run6 it rejected a similar beam as "too muted"). The user accepted this run; the README reports the Critic's inconsistent color judgment as an observation.
