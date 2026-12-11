# AI_Eng_painter_agent_with_ADK

AI Engineering Assignment 3: a **Painter** agent and a **Critic** agent, built with Google ADK, take turns drawing on a 200x200 canvas. The Painter draws with tools. The Critic looks at the rendered PNG and gives feedback, or stops the process.

## Subject prompt

> A lighthouse by the sea at dusk: a tall red-and-white striped lighthouse tower standing on dark rocks, a glowing lamp at the top casting a yellow beam of light across the sky, waves in the sea, and a gradient evening sky from deep blue at the top to orange near the horizon.

## How to run

Requires Python 3.11 or newer (tested with 3.14.2), and access to the Lehmus AI API, which works only on the University network or VPN.

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -c "import google.adk; print(google.adk.__version__)"   # 2.14.1
```

Copy `.env.example` to `.env` and fill in:

| Variable | Meaning |
|---|---|
| `LEHMUS_API_KEY` | API key (required, never commit it) |
| `MODEL` | Gemma 4 31B model ID (required) |
| `LEHMUS_BASE_URL` | Optional, defaults to `https://api.lehmus-ai.oulu.fi/v1` |

Then:

```bash
python main.py          # full run: until the Critic stops, or 30 rounds
python test_canvas.py   # offline unit tests for the drawing tools
python test_agents.py   # offline tests for the history, rubric and Critic view
```

Outputs go to `output/`: `round_001.png`, `round_002.png`, … (one per round) and `conversation_log.txt` (the full Painter/Critic transcript, also printed to the console). Each new run deletes the previous run's `round_*.png` files so that the progression is never mixed with an older run. A round takes a few minutes with this model. The images and logs of all 9 development runs are kept in `history_trial_run/` (see [Trial runs](#trial-runs)).

The Gemma 4 model on Lehmus AI has since been shut off, so runs can no longer be repeated. The saved images and logs are the record of how the system behaved.

## Files

| File | Purpose |
|---|---|
| `canvas.py` | 200x200 Pillow canvas, the 4 drawing tools, PNG encoding, per-round saving |
| `agents.py` | The model, Painter and Critic `LlmAgent`s, callbacks, and `root_agent` (a `LoopAgent`) |
| `main.py` | Loads `.env`, makes one `Runner.run_async` call, logs every event |
| `test_canvas.py` | Plain-assert tests for the canvas (also runs under pytest) |
| `test_agents.py` | Plain-assert tests for the shared history, the instructions and the Critic's view (no network) |
| `history_trial_run/` | Round images and conversation logs of every development run (`run1_*` … `run9_*`) |

## Design decisions

**Pattern: iterative refinement (generator → critic loop).** `root_agent = LoopAgent(sub_agents=[painter, critic], max_iterations=30)`. One loop iteration is one round: the Painter draws, then the Critic reviews. The Critic ends the loop with ADK's built-in `exit_loop` tool, which sets `escalate`. Otherwise the loop stops at 30 rounds. `main.py` makes a single `runner.run_async(...)` call and only consumes the event stream. There is no Python loop over rounds or agents. I chose `LoopAgent` over a `Workflow` graph because the process is a fixed two-step cycle with a stop signal, which is exactly what `LoopAgent` models. The `DeprecationWarning` it prints in 2.14.1 is expected.

**Both agents see the actual image.** A `before_model_callback` on both agents appends the current canvas as a `types.Part(inline_data=Blob(mime_type="image/png"))` to every model request. LiteLLM converts it into an OpenAI `image_url` message. Because the callback runs on every model call, the Painter also sees the result of its own tool calls within a turn, so it never draws blind. The image is added to the request only, not to session history, so images don't pile up.

**Round images.** The Painter's `after_agent_callback` increments `state["round"]` and saves `output/round_NNN.png` before the Critic runs. The Critic therefore reviews exactly the saved image.

**Feedback handoff.** The Critic has `output_key="critique"`, so its review is stored in session state. The Painter's instruction is a function that inserts the subject, the round number, a coordinate-system guide and the latest critique.

**Bounded context.** Both agents use `include_contents="none"`. Earlier rounds reach them only through the latest critique, the shared history (below) and the canvas image, while the Painter still sees its own tool calls within the current turn. Without this, 30 rounds of tool calls would flood the model's context.

**Distinct roles.** The Painter's instruction says it draws with tools, builds on the existing canvas instead of repainting, paints background first, makes a batch of 3–15 tool calls, then summarizes. The Critic has no drawing tools. Its instruction says it is reviewing visual output, requires three labeled sections (WHAT WORKS WELL / WHAT SHOULD CHANGE / SUGGESTIONS FOR NEXT ITERATION, with coordinates and hex colors), and scores the drawing against the stop rubric (below) before deciding whether to call `exit_loop`.

**Tools (4, all multi-pixel).**

| Tool | Why |
|---|---|
| `draw_rectangle(x1,y1,x2,y2,color)` | Sky and sea bands, tower stripes, horizon: large areas in one call |
| `draw_ellipse(cx,cy,rx,ry,color)` | Lamp glow, foam |
| `draw_line(x1,y1,x2,y2,width,color)` | Wave crests, light rays, railings, outlines |
| `draw_polygon(points,color)` | Tapered tower, lantern cap, the beam triangle, jagged rocks |

Every tool validates its input: colors must be `#rrggbb` or `#rrggbbaa`, polygons need at least 3 points, widths and radii must be at least 1, and coordinates must be numbers. Errors return `{"status": "error", "message": ...}`, so the model can correct itself instead of crashing the run. Early logs (such as [run1](history_trial_run/run1_conversation_log.txt)) had 49 rejected colors, and none of them was a wrong hex value: they were valid colors wrapped in literal quotes (`'"#FFFFFF"'`) or 8-digit colors asking for transparency. So the tools now strip surrounding quotes and accept `#rrggbbaa`, blending it onto the canvas (`ImageDraw.Draw(img, "RGBA")`). After that change there were no rejected colors, and the Painter used translucency on its own for the beam and foam. Coordinates outside 0–199 are clipped. Docstrings describe the coordinate system because ADK sends them to the model as tool descriptions.

**Model.** Both agents share `LiteLlm(model="openai/<MODEL>", api_base=..., api_key=...)`, configured from environment variables. `RunConfig(max_llm_calls=1000)` guards against a runaway tool loop.

**Shared memory: the last 3 rounds.** With `include_contents="none"`, an agent would otherwise forget everything except the latest critique. The Critic's `after_agent_callback` appends `{round, painter_summary, critique, scores}` to `state["history"]` and keeps only the last 3 entries. Both instructions show this history, oldest first, with the note that the current image is the truth. The Painter ends every turn with an `ELEMENTS:` line listing where it drew each element, which it uses as a map when it repaints a band. The Critic's copy of the history leaves those lines out (`format_history(state, with_elements=False)`), so it judges positions from the image and not from the Painter's labels. The history is what lets the Critic notice that a request has failed twice and suggest a different technique instead, and what makes the plateau stop rule possible.

**The Critic judges the image alone.** ADK hands the Painter's current-round reply to the Critic as a user-role "For context: ..." message. A Critic `before_model_callback` (`critic_view`) removes it, keeping only the Critic's own tool calls, and then attaches the PNG. In an early smoke test the Critic had read the Painter's summary ("the rocks are now irregular") and stopped in round 2 on the strength of that claim.

**Stop rubric.** Both agents get the same rubric of 8 elements, each scored 0 (missing or wrong), 1 (partly met) or 2 (met), with definitions a flat-shape drawing can actually satisfy:

| Element | 2 means |
|---|---|
| tower | tapered, white with at least 3 red stripes |
| cap | a dark lantern housing wider than the tower top and clearly bigger than the lamp, with the lamp drawn on it |
| window | one small window centered on the tower, about halfway up |
| rocks | at least 3 overlapping irregular polygons with jagged edges (smooth ovals score 1) |
| lamp | a bright yellow or white spot on the cap |
| beam | a yellow wedge from the lamp, widening into the sky |
| sea | at least 6 wave or foam marks across the whole sea |
| sky | at least 4 color bands from deep blue to orange (bands count as a gradient) |

The Critic starts every reply with `SCORES: tower= cap= window= rocks= lamp= beam= sea= sky=` and calls `exit_loop` when every element is 2, or when no score has improved for 2 rounds and every element is at least 1. There is deliberately no minimum number of rounds.

Each rule exists because a trial run (see [Trial runs](#trial-runs)) exposed a gap:

- **Loose criteria never stop.** In a 10-round trial with "stop when it looks good" (run1), the Critic never stopped. It asked for the same sky fix 5 times, and in round 5 the Painter painted a sky band over its own tower. This led to the rubric, the history and the plateau rule.
- **Clauses are skipped, scored elements are not.** The cap and window began as clauses inside `tower`. In run4 the Painter redrew the tower and lost both the lamp and the dark cap. The lamp, scored on its own, scored 0 and came back the next round. The cap was passed with tower=2 and never came back. Cap and window became separate elements.
- **Size rules beat position words.** "A dark cap above the lamp" was satisfied by a dark box no taller than the lamp (run5), and the Critic scored it 2 (its history said `CAP x88-112 y50-60`). The cap now has to be clearly bigger than the lamp, and the Critic no longer sees coordinate labels.
- **"Irregular" needed an example of what is not.** Three stacked ellipses passed as "overlapping irregular shapes" (run6). Smooth ovals are now explicitly a 1.
- **A translucent-beam rule was tried and dropped.** Requiring the sky to show through the beam (run7) made the Painter fix it by drawing another translucent wedge on top each round. The layers added up to an opaque olive wedge stuck at beam=1. The beam is back to "a yellow wedge".

## Trial runs

Every development run is saved in `history_trial_run/` as `runN_round_NNN.png` plus `runN_conversation_log.txt`. Run9 is the final run (the same files as `output/`).

| Run | What was tested | Rounds | Outcome |
|---|---|---|---|
| run1 | Loose criteria ("stop when it looks good"), no history | 10 | Never stopped; repeated sky requests; tower painted over in round 5 |
| run2 | Strict rubric (smoke test) | 2 | Stopped with all 2s |
| run3 | Tolerant colors (quotes stripped, `#rrggbbaa` accepted) | 3 | Stopped with all 2s, no rejected colors |
| run4 | First full run, 6 elements | 3 | Stopped, but the dark cap was lost in round 2 and never came back |
| run5 | 8 elements (separate cap and window) | 2 | Stopped; a cap as small as the lamp scored 2 |
| run6 | Bigger-cap rule, coordinate-free Critic history | 3 | Stopped; stacked ellipses passed as rocks |
| run7 | Translucent-beam rule | 3 | No stop; stacked translucent wedges stuck at beam=1 (rule rolled back) |
| run8 | Jagged-polygon rocks, beam back to "a yellow wedge" | 3 | No stop within 3 rounds (tower stayed at 1) |
| run9 | Final rubric (this README) | 2 | Stopped with all 2s (the deliverable in `output/`) |

The smoke test that led to `critic_view` (the Critic reading the Painter's summary) ran before runs were saved, so its images are not kept.

## Observations

The final run stopped by itself after **2 rounds**, with the Critic calling `exit_loop` on all 2s. There were no tool errors.

| Round | tower | cap | window | rocks | lamp | beam | sea | sky |
|---|---|---|---|---|---|---|---|---|
| 1 | 2 | 2 | 2 | 1 | 2 | 2 | 1 | 2 |
| 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |

**What went well**

- **Round 1 laid down the whole composition** in one batch: 4 sky bands, sea, rocks, a tapered tower with 3 stripes, a window, a dark cap, the lamp and the beam. The Critic's round 1 feedback named exactly the two weak elements (rocks were one block, only 4 foam lines) and gave coordinates and hex colors for fixing them.
- **Round 2 fixed exactly those two** without touching anything else: it added jagged rock polygons and 5 more foam lines. Earlier runs repainted whole areas and lost elements. The history and the "build on the canvas" instruction prevented that here.
- **Measurable criteria made the Critic consistent** on everything countable (bands, stripes, wave marks), and the stop came from the rubric instead of a vague sense of done.
- **Tolerant tools paid off.** The Painter still sends colors in literal quotes (`'"#ffffff"'`), and they are accepted instead of becoming error round-trips.

**What went wrong**

- **The beam is not really yellow.** The Painter drew it once as `#ffff0044` (about 27% opacity) over the dark sky, so it looks olive-grey, and the Critic scored it 2 in both rounds. In an earlier run the Critic rejected a similar beam as "too muted". The Critic is reliable on counts and sizes, but its judgment of color and opacity varies from run to run. A rule such as "bright, clearly yellow (not grey or olive)" would probably catch it.
- **The model reaches for translucency on its own.** Once `#rrggbbaa` was accepted, the Painter used it for the beam in almost every run, and layering translucent shapes is the main way it makes things muddier instead of better.
- **The rubric is the ceiling.** Since every element hit 2 in round 2, the run stopped there. The picture meets every definition, but it is a simple flat drawing: the rubric decides how good "good enough" is.
- **Each fix revealed the next gap.** Over the trial runs, every rule closed one loophole and the Painter found the next weakest wording (a cap as small as the lamp, ovals as "irregular rocks"). An LLM critic enforces what is written precisely and skims what is not.

