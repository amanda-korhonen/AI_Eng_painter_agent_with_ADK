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

Outputs go to `output/`: `round_001.png`, `round_002.png`, … (one per round) and `conversation_log.txt` (the full Painter/Critic transcript, also printed to the console). Each new run deletes the previous run's `round_*.png` files so that the progression is never mixed with an older run. A round takes a few minutes with this model.

## Files

| File | Purpose |
|---|---|
| `canvas.py` | 200x200 Pillow canvas, the 4 drawing tools, PNG encoding, per-round saving |
| `agents.py` | The model, Painter and Critic `LlmAgent`s, callbacks, and `root_agent` (a `LoopAgent`) |
| `main.py` | Loads `.env`, makes one `Runner.run_async` call, logs every event |
| `test_canvas.py` | Plain-assert tests for the canvas (also runs under pytest) |
| `test_agents.py` | Plain-assert tests for the shared history, the instructions and the Critic's view (no network) |

## Design decisions

**Pattern: iterative refinement (generator → critic loop).** `root_agent = LoopAgent(sub_agents=[painter, critic], max_iterations=30)`. One loop iteration is one round: the Painter draws, then the Critic reviews. The Critic ends the loop with ADK's built-in `exit_loop` tool, which sets `escalate`. Otherwise the loop stops at 30 rounds. `main.py` makes a single `runner.run_async(...)` call and only consumes the event stream. There is no Python loop over rounds or agents. I chose `LoopAgent` over a `Workflow` graph because the process is a fixed two-step cycle with a stop signal, which is exactly what `LoopAgent` models. The `DeprecationWarning` it prints in 2.14.1 is expected.

**Both agents see the actual image.** A `before_model_callback` on both agents appends the current canvas as a `types.Part(inline_data=Blob(mime_type="image/png"))` to every model request. LiteLLM converts it into an OpenAI `image_url` message. Because the callback runs on every model call, the Painter also sees the result of its own tool calls within a turn, so it never draws blind. The image is added to the request only, not to session history, so images don't pile up.

**Round images.** The Painter's `after_agent_callback` increments `state["round"]` and saves `output/round_NNN.png` before the Critic runs. The Critic therefore reviews exactly the saved image.

**Feedback handoff.** The Critic has `output_key="critique"`, so its review is stored in session state. The Painter's instruction is a function that inserts the subject, the round number, a coordinate-system guide and the latest critique.

**Bounded context.** Both agents use `include_contents="none"`. Earlier rounds reach them only through the critique and the canvas image, while the Painter still sees its own tool calls within the current turn. Without this, 30 rounds of tool calls would flood the model's context.

**Distinct roles.** The Painter's instruction says it draws with tools, builds on the existing canvas instead of repainting, paints background first, makes a batch of 3–15 tool calls, then summarizes. The Critic has no drawing tools. Its instruction says it is reviewing visual output, requires three labeled sections (WHAT WORKS WELL / WHAT SHOULD CHANGE / SUGGESTIONS FOR NEXT ITERATION, with coordinates and hex colors), and gives concrete criteria for calling `exit_loop`.

**Tools (4, all multi-pixel).**

| Tool | Why |
|---|---|
| `draw_rectangle(x1,y1,x2,y2,color)` | Sky and sea bands, tower stripes, horizon: large areas in one call |
| `draw_ellipse(cx,cy,rx,ry,color)` | Lamp glow, foam, rounded rocks |
| `draw_line(x1,y1,x2,y2,width,color)` | Wave crests, light rays, railings, outlines |
| `draw_polygon(points,color)` | Tapered tower, lantern cap, the beam triangle, jagged rocks |

Every tool validates its input: colors must be `#rrggbb` or `#rrggbbaa`, polygons need at least 3 points, widths and radii must be at least 1, and coordinates must be numbers. Errors return `{"status": "error", "message": ...}`, so the model can correct itself instead of crashing the run. Early logs had 49 rejected colors, and none of them was a wrong hex value: they were valid colors wrapped in literal quotes (`'"#FFFFFF"'`) or 8-digit colors asking for transparency. So the tools now strip surrounding quotes and accept `#rrggbbaa`, blending it onto the canvas (`ImageDraw.Draw(img, "RGBA")`). After that change there were no rejected colors, and the Painter used translucency on its own for the beam and foam. Coordinates outside 0–199 are clipped. Docstrings describe the coordinate system because ADK sends them to the model as tool descriptions.

**Model.** Both agents share `LiteLlm(model="openai/<MODEL>", api_base=..., api_key=...)`, configured from environment variables. `RunConfig(max_llm_calls=1000)` guards against a runaway tool loop.

## Observations

_To be filled in from the final run._

