"""Painter + Critic agents orchestrated by an ADK LoopAgent."""
import os
import re

from google.adk.agents import LlmAgent, LoopAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models.lite_llm import LiteLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.tools import exit_loop
from google.genai import types

import canvas

OUTPUT_DIR = "output"
MAX_ROUNDS = 30
HISTORY_N = 3
DEFAULT_BASE_URL = "https://api.lehmus-ai.oulu.fi/v1"

SUBJECT = (
    "A lighthouse by the sea at dusk: a tall red-and-white striped lighthouse tower "
    "standing on dark rocks, a glowing lamp at the top casting a yellow beam of light "
    "across the sky, waves in the sea, and a gradient evening sky from deep blue at the "
    "top to orange near the horizon."
)

RUBRIC = """RUBRIC (each element scored 0-2: 2 = definition fully met, 1 = partly met, 0 = missing or wrong).
The drawing is made only of flat-color shapes, so judge against what such shapes can do, but be strict:
- tower: tapered tower, white with at least 3 red stripes
- cap: a black or very dark lantern cap (housing) at the top of the tower, wider than the top of the tower
  and clearly bigger than the lamp, so dark shows above the lamp and on both sides of it; the lamp is
  drawn on top of it (a dark shape no bigger than the lamp is a 1)
- window: one small dark or lit-yellow window centered on the middle of the tower, about halfway up,
  clearly narrower than the tower (near the top or the edge is a 1)
- rocks: dark rocks under the tower built from at least 3 overlapping irregular polygons with jagged or
  uneven edges; smooth ovals or circles are not irregular (rocks made mostly of ovals, or one block, are a 1)
- lamp: a bright yellow/white spot drawn on the cap at the top of the tower
- beam: a yellow wedge that starts at the lamp and widens into the sky
- sea: at least 6 wave or foam marks spread across the whole sea (3 lines is a 1)
- sky: a sunset gradient of at least 4 distinct color bands from deep blue (top) to orange (horizon);
  3 bands is a 1. Bands COUNT as a gradient: a perfectly smooth gradient is impossible with these
  tools and must not be demanded"""

_SCORES = re.compile(r"SCORES:\s*([^\n]+)")

model = LiteLlm(
    model=f"openai/{os.environ.get('MODEL', '')}",
    api_base=os.environ.get("LEHMUS_BASE_URL") or DEFAULT_BASE_URL,
    api_key=os.environ.get("LEHMUS_API_KEY", ""),
)


def show_canvas(callback_context: CallbackContext, llm_request: LlmRequest):
    """Attach the current canvas PNG to every model request (not stored in history)."""
    llm_request.contents.append(
        types.Content(
            role="user",
            parts=[
                types.Part(text="This is the current 200x200 canvas:"),
                types.Part(inline_data=types.Blob(mime_type="image/png", data=canvas.png_bytes())),
            ],
        )
    )
    return None


def critic_view(callback_context: CallbackContext, llm_request: LlmRequest):
    """Critic sees only the image: drop the Painter's current-round reply, keep its own tool turns."""
    llm_request.contents = [
        c for c in llm_request.contents
        if c.role == "model" or any(p.function_response for p in (c.parts or []))
    ]
    return show_canvas(callback_context, llm_request)


def save_round_image(callback_context: CallbackContext):
    """After the Painter's turn: bump the round counter and save round_NNN.png."""
    n = callback_context.state.get("round", 0) + 1
    callback_context.state["round"] = n
    canvas.save_round(n, OUTPUT_DIR)
    return None


def record_round(state) -> None:
    """Append this round's summary/critique/scores to state["history"], keeping the last HISTORY_N.

    `state` is any dict-like object (ADK State or a plain dict). A new list is assigned
    so ADK registers the state change.
    """
    critique = state.get("critique") or ""
    match = _SCORES.search(critique)
    entry = {
        "round": state.get("round", 0),
        "painter_summary": state.get("painter_summary") or "(no summary)",
        "critique": critique or "(no critique)",
        "scores": match.group(1).strip() if match else "(none given)",
    }
    state["history"] = (list(state.get("history") or []) + [entry])[-HISTORY_N:]


def save_history(callback_context: CallbackContext):
    record_round(callback_context.state)
    return None


def _summary(text: str, with_elements: bool) -> str:
    if with_elements:
        return text
    # The Critic must judge positions from the image, not from the Painter's coordinate labels.
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("ELEMENTS:")).strip()


def format_history(state, with_elements: bool = True) -> str:
    history = state.get("history") or []
    if not history:
        return "No history yet."
    blocks = [
        f"--- Round {h['round']} ---\n"
        f"Painter summary: {_summary(h['painter_summary'], with_elements)}\n"
        f"Critic scores: {h['scores']}\n"
        f"Critic feedback:\n{h['critique']}"
        for h in history
    ]
    return (
        f"HISTORY OF THE LAST {len(history)} ROUND(S), oldest first. The current image is the truth; "
        "the history only explains how you got here.\n" + "\n".join(blocks)
    )


def painter_instruction(ctx: ReadonlyContext) -> str:
    n = ctx.state.get("round", 0) + 1
    critique = ctx.state.get("critique") or "No feedback yet. This is the first round: start the drawing."
    return f"""You are the Painter, a digital artist drawing on a 200x200 pixel canvas using drawing tools.

SUBJECT: {SUBJECT}

This is round {n} of at most {MAX_ROUNDS}. You can see an image of the current canvas in every message.
The canvas persists between rounds: build on what is already there and do not repaint everything
from scratch. Paint over areas to fix them.

Coordinate system: (0, 0) is the top-left corner, x increases to the right, y increases downward,
valid values 0..199. The centre is (100, 100). Colors are hex strings like "#d62828".

Tools: draw_rectangle (filled box), draw_ellipse (filled ellipse/circle), draw_line (thick line),
draw_polygon (filled shape from [x, y] points). Shapes drawn later appear on top of earlier ones,
so paint background first and details last. If you repaint a full-width sky or sea band, it covers
everything in that area: redraw the elements it covers (see the ELEMENTS lines in the history), or
paint the band only around them.

The Critic judges your drawing with this rubric:
{RUBRIC}

{format_history(ctx.state)}

LATEST CRITIC FEEDBACK:
{critique}

Your job this round:
1. Look at the canvas image, the latest feedback and the history. Do not keep retrying an approach
   the history shows has already failed; try a different technique instead.
2. Make ONE batch of roughly 3 to 15 tool calls that address the feedback (or, in round 1, lay down
   the whole composition: sky, sea, rocks, tower, window, cap, lamp, beam). Never resend the same calls.
3. Then stop calling tools and reply with:
   - one short paragraph summarizing what you changed, and
   - a final line starting with "ELEMENTS:" listing every element and its approximate coordinates, e.g.
     ELEMENTS: TOWER x92-108 y60-140, stripes y60-75/90-105/120-140 | WINDOW x97-103 y95-103 | CAP x84-116 y38-62 | LAMP (100,52) r6 | BEAM (100,52)(199,27)(199,77) | ROCKS x60-140 y140-199 | SKY bands y0-80/80-95/95-110/110-120 | SEA y120-199
"""


def critic_instruction(ctx: ReadonlyContext) -> str:
    n = ctx.state.get("round", 0)
    return f"""You are the Critic, an art reviewer. You evaluate a digital drawing and do NOT draw.
The image attached to the message is the Painter's canvas after round {n} of at most {MAX_ROUNDS}.
Base your review only on what you actually see in that image.

The Painter is trying to draw: {SUBJECT}

Coordinates for your suggestions: (0, 0) is the top-left corner, x to the right, y downward, 0..199.

{RUBRIC}

{format_history(ctx.state, with_elements=False)}

Be consistent: only change a score from the previous round if the image visibly changed in that area.
Do not repeat a request that the history shows the Painter has already tried twice: either accept the
result if it meets the rubric, or suggest a clearly different technique.

STOPPING RULE (you decide): call the exit_loop tool when EITHER
  (a) every element scores 2, OR
  (b) plateau: the history shows no element's score improved over the last 2 rounds, and every element
      currently scores at least 1.
Never stop while any element scores 0.

Reply format. The first line is always:
SCORES: tower=<0-2> cap=<0-2> window=<0-2> rocks=<0-2> lamp=<0-2> beam=<0-2> sea=<0-2> sky=<0-2>

If you stop: after the SCORES line write one sentence explaining why the drawing is done (all 2s, or
plateau), then call exit_loop.

Otherwise, after the SCORES line write:
WHAT WORKS WELL:
- ...
WHAT SHOULD CHANGE:
- ...
SUGGESTIONS FOR NEXT ITERATION:
- concrete, specific steps with approximate coordinates, sizes and hex colors (at most 5 items),
  focusing on the lowest-scoring elements
and do not call any tool.
"""


painter = LlmAgent(
    name="painter",
    model=model,
    description="Draws the subject on the canvas with drawing tools.",
    instruction=painter_instruction,
    tools=canvas.TOOLS,
    output_key="painter_summary",
    include_contents="none",
    before_model_callback=show_canvas,
    after_agent_callback=save_round_image,
)

critic = LlmAgent(
    name="critic",
    model=model,
    description="Visually evaluates the canvas, scores it against the rubric, and gives feedback or stops the loop.",
    instruction=critic_instruction,
    tools=[exit_loop],
    output_key="critique",
    include_contents="none",
    before_model_callback=critic_view,
    after_agent_callback=save_history,
)

root_agent = LoopAgent(
    name="painting_loop",
    sub_agents=[painter, critic],
    max_iterations=MAX_ROUNDS,
)
