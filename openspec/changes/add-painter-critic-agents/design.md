# Design

## Context

This is a greenfield repository (README, `.gitignore` and `.env` only). The motivation is in proposal.md and the behavior contract is in `specs/`. Hard constraints: `google-adk==2.14.1`, `litellm==1.109.1`, Python 3.11 or newer, the Lehmus Gemma 4 31B model through `LiteLlm("openai/<id>")`, and ADK-native orchestration only. The local interpreter is Python 3.14, which is newer than what these pinned versions were released against (see Risks).

## Goals / Non-Goals

**Goals:**
- The smallest codebase that meets every grading criterion: three source files, one test file, requirements and README.
- Both agents see real PNG pixels on every model call.
- Context size stays bounded across up to 30 rounds.

**Non-Goals:**
- Choosing the subject at runtime, an `adk web` UI, resuming runs, or parallel or remote execution.
- Undo or layers on the canvas. The Painter fixes mistakes by painting over them.

## Decisions

### File layout
- `canvas.py`: holds a module-level Pillow `Image` (200x200, white) plus the tools `draw_rectangle`, `draw_ellipse`, `draw_line` and `draw_polygon`, and the helpers `png_bytes()` and `save_round(n, out_dir)`. Each tool returns `{"status": "ok"}` or `{"status": "error", "message": ...}`, the ADK convention for a tool result the model can read. Tools use `ImageDraw` and clip coordinates with `max(0, min(199, v))`. Colors are validated as `#rrggbb` or `#rrggbbaa` (see Color handling).
- `agents.py`: builds the model, both `LlmAgent`s, the callbacks and `root_agent = LoopAgent(...)`.
- `main.py`: loads `.env`, checks the required variables, creates an `InMemorySessionService` and a `Runner`, then makes **one** `runner.run_async(...)` call and streams its events to the console and to `output/conversation_log.txt`.
- `test_canvas.py`: plain-assert tests for the canvas scenarios. They run with `python test_canvas.py` and are pytest-compatible, without adding pytest as a dependency.
- Alternative considered: an ADK package layout (`painter_agent/agent.py`) for `adk run`/`adk web`. Rejected because it adds structure nobody asked for. `agents.py` still exports `root_agent`, so moving it later is trivial.

### Color handling: tolerant parsing and alpha blending
Trial logs had no wrong hex values. All 49 rejections were either a valid color wrapped in literal quotes (`'"#FFFFFF"'`, a tool-call encoding slip) or an 8-digit color asking for transparency (a soft beam, foam). Tools strip surrounding quotes and whitespace before validating, and they draw with `ImageDraw.Draw(_img, "RGBA")`, which blends an alpha fill onto the RGB canvas. The canvas stays RGB, so PNG output and the vision input don't change. Alternatives rejected: dropping the alpha silently (the model would think it painted a soft beam and get a solid wedge over the tower), and rejecting with a clearer message (it wastes no retries, but refuses an effect that helps the beam and sea elements).

### Orchestration: `LoopAgent(sub_agents=[painter, critic], max_iterations=30)`
This is the iterative-refinement (generator/critic) pattern the brief describes, and the brief explicitly allows `LoopAgent`. The Critic gets ADK's built-in `exit_loop` tool, which sets `escalate`, so the loop ends after the Critic's turn. The `DeprecationWarning` is accepted.
Alternative: a 2.x `Workflow` graph. Rejected because it is more code for the same two-step cycle and the API is newer, so it is riskier against the pin.

### Vision input via `before_model_callback`
On both agents, a `before_model_callback` appends a `types.Content(role="user", parts=[types.Part(text="Current canvas:"), types.Part(inline_data=types.Blob(mime_type="image/png", data=canvas.png_bytes()))])` to `llm_request.contents`. LiteLLM turns this into an OpenAI `image_url` data-URI message. The callback changes only the outgoing request and never session history, so images do not pile up. Because it runs on every model call, the Painter also sees what its own tool calls just did.
Alternative: returning the image from a "look" tool. Rejected because many OpenAI-compatible backends drop images inside tool results, and it costs a tool round-trip.

### Critic judges the image alone: `critic_view` callback
With `include_contents="none"`, ADK still passes the other agent's last reply into the turn as a user-role "For context" message, so in the first smoke test the Critic read the Painter's summary of the round ("rocks are now jagged, irregular") and echoed it when it stopped. The Critic therefore uses its own `before_model_callback`, `critic_view`: it removes user-role contents that are not its own function responses (model-role contents and `function_response` parts are kept, so the `exit_loop` call/response pair stays valid), then calls `show_canvas`. The Painter keeps the plain `show_canvas`. Earlier rounds' summaries still reach the Critic through the history, which helps it judge whether a requested fix was attempted.
Alternative: `include_contents` cannot express "drop other agents only", and dropping the Painter's `output_key` would also remove it from the history.

### Round counter and image saving: Painter `after_agent_callback`
The callback increments `state["round"]` and calls `canvas.save_round(round, "output")`. That happens after the Painter's turn and before the Critic runs, so the Critic sees exactly the image saved for that round, as the spec requires. `before_model_callback` re-renders from the same in-memory canvas, which the Critic cannot change, so the saved file and the Critic's image match.

### Feedback handoff: `output_key="critique"` plus instruction providers
The Critic's final text is written to `state["critique"]`. The Painter's instruction is a function (an ADK `InstructionProvider`) that builds the role, the subject prompt, the round number, a description of the coordinate system and `state.get("critique", "No feedback yet. Start the drawing.")`. Using a function instead of `{critique?}` templating avoids depending on template edge cases in this ADK version.

### Shared round history: `state["history"]`, written by the Critic's `after_agent_callback`
The Painter gets `output_key="painter_summary"`, and the Critic already has `output_key="critique"`. A new `after_agent_callback` on the Critic appends `{"round", "painter_summary", "critique", "scores"}` to `state["history"]` and trims the list to the last `HISTORY_N = 3` entries. It is the one place that sees both outputs of a finished round. `scores` is the Critic's `SCORES:` line, pulled out with a regex, or `"(none given)"` if it is missing. The code only records the line and never acts on it, because the Critic itself decides when to stop (decision (a)). A small `format_history(state)` helper renders the entries oldest first, or "No history yet." when there are none. Both instruction providers include its output, with the line "The current image is the truth; the history only explains how you got here."
Alternatives: having each agent keep its own list was rejected because it means two writers, two formats and a risk of the lists drifting apart. Turning on `include_contents="default"` was rejected because it brings back every tool call from every round and floods the context.

### Critic instruction becomes a provider function
The Critic needs the history and the current round number, so its static `CRITIC_INSTRUCTION` string becomes `critic_instruction(ctx)`, the same pattern the Painter uses. A module-level `RUBRIC` text holds the eight strict element definitions from the spec (4+ sky bands, 6+ wave marks, 3+ red stripes, a dark lantern housing clearly bigger than the lamp, a centered window, beam starting at the lamp, overlapping rock shapes); there is deliberately no minimum round count, and both agents' instructions include it: the Painter learns what "done" means, and the Critic scores against it. The Critic's output format is: `SCORES: tower= cap= window= rocks= lamp= beam= sea= sky=` (each 0-2), then the three labeled sections, or one stop sentence followed by the `exit_loop` call. The instruction also says: "Do not repeat a request the history shows the Painter has already tried twice. Either accept the result if it meets the rubric, or suggest a different technique."

Cap and window are separate elements rather than clauses of `tower` because the Critic enforces scored elements and skips clauses. In the first full run the Painter redrew the tower in round 2 and lost both the lamp and the dark cap. The lamp, its own element, scored 0 and was restored in round 3. The cap, then the last clause of the tower definition, was passed with tower=2 in rounds 2 and 3 and never came back.

The cap is defined as a dark housing the lamp is drawn on, sized by what must show around the lamp (dark above it and on both sides). In the first 8-element smoke test the Painter drew a dark box exactly as tall as the lamp, nothing dark showed above the lamp, and the Critic still scored cap 2. A size rule the Critic can check in the image replaces the vaguer "above the lamp". The user prefers the lamp drawn on the housing over a roof floating above it.

Rocks are defined by the look that the earlier wording let through. In the last 8-element smoke test (`run6`), round-1 rocks were one polygon (rocks 0). In round 2 the Painter added three ellipses on top and the Critic scored rocks 2 for "overlapping irregular shapes", although ovals are smooth and regular. Rocks now need jagged or uneven polygons, and mostly-oval rocks are a 1. The beam was translucent in round 1 (`#ffff0044`), and the Critic scored it 1 as "too dark/muted; should be a bright yellow wedge", so the Painter switched to opaque `#ffff00`. That hid the sky and the right side of the cap. A translucent-beam rule was tried next (sky visible through it, solid or muddy is a 1) and rolled back after one smoke test (`run7`): the Painter fixed the beam by drawing another translucent wedge on top of the old one each round (`#ffff0044`, `#ffff0044`, `#ffff0066`), the layers added up to an opaque olive wedge, and beam stayed at 1 while the Critic would plateau-stop. With the plain "yellow wedge" rule, one opaque `#ffff00` beam covers any earlier attempt, so the beam can always be fixed in one step. The cost is that the solid beam still covers the right side of the cap.

The Critic's history leaves out the Painter's `ELEMENTS:` lines: `format_history(state, with_elements=False)` drops those lines from each summary. In that smoke test the round-2 Critic had `CAP x88-112 y50-60` in its history and may have trusted the label over the image. The Painter keeps the lines, since they are its memory of where things are when it repaints a band.

### Painter element map
The Painter's instruction asks for a final reply of one short paragraph plus an `ELEMENTS:` line with coordinates (see the spec for the format). The instruction also says: "If you repaint a full-width sky or sea band, redraw any element from the ELEMENTS map that it covers, or paint the band only around those elements." This targets the round 5 regression seen in the trial run.

### Bounded context: `include_contents="none"` on both agents
Prior rounds reach each agent only through state (the critique) and the canvas image. Without this setting, 30 rounds of tool calls would flood Gemma's context. Within a turn, ADK still supplies the agent's own current-turn tool calls and responses, so the Painter's tool loop keeps working. **Verify this early** (task 3.4). If the Painter loses its own tool results under `none`, fall back to the default `include_contents` and keep the injected image as the source of truth.

### Painter turn termination
The instruction tells the Painter to make a batch of tool calls (roughly 3–15 shapes) and then reply with a one-paragraph summary of what it changed, which ends its turn. As a safety net, `RunConfig(max_llm_calls=1000)` stops a runaway tool loop from burning the quota.

### Model config
`LiteLlm(model=f"openai/{MODEL}", api_base=LEHMUS_BASE_URL or "https://api.lehmus-ai.oulu.fi/v1", api_key=LEHMUS_API_KEY)`. Both agents share one instance. Variable names match `.env.example`: `LEHMUS_API_KEY` and `MODEL` are required, and `LEHMUS_BASE_URL` falls back to the Lehmus URL when empty. Variables load through `python-dotenv` (already a dependency of google-adk, so it is not pinned separately).

### Logging
`main.py` formats each event as `[round N] <author>: <text>`, or `<author> -> tool(args)` for function calls and `<- result` for responses, and writes each line with `print` and to the log file. Image bytes are never logged. The round number comes from `session.state` through the event's `actions.state_delta`, or from a local counter updated when the Painter's turn ends.

## Risks / Trade-offs

- [Gemma 4 through the OpenAI-compatible API emits tool calls as plain text instead of structured `tool_calls`] → Smoke-test one Painter round first (task 3.4). If tool calls fail, tighten the instructions with explicit JSON argument examples and confirm that LiteLLM's function-calling support flag is set for this model.
- [Python 3.14 has no wheels for some pinned transitive dependencies] → The README tells users to create the venv with Python 3.11–3.13 (`py -3.12 -m venv .venv`). Test on that version.
- [The Critic stops too early, for example in round 1, or never] → In a 10-round trial with loose criteria it never stopped. Now the rubric defines "good enough" in drawable terms, and the plateau rule (no improvement for 2 rounds, every element at least 1) catches diminishing returns. The 30-round cap remains the backstop. Report the actual stop round and scores in the README observations.
- [Gemma scores inconsistently, for example sky=2 one round and sky=1 the next with no change] → The history shows the Critic its own previous scores, and the instruction asks it to change a score only for a visible change. Inconsistency can still trigger or delay the plateau rule, which is acceptable because the Critic is the judge by design.
- [Old history misleads an agent into re-fixing something already fixed] → N stays at 3, and the instructions state that the image takes precedence.
- [The Painter repaints from scratch every round and erases progress] → The instruction says the canvas persists between rounds and to change only what the critique asks for.
- [The Lehmus API is reachable only on the university network or VPN] → Unit tests cover the canvas offline. A full run needs VPN, which the README states.
- [The `include_contents="none"` behavior differs in 2.14.1] → Covered by the verification step above, with a defined fallback.

## Migration Plan

Not applicable (greenfield). To roll back, delete the new files.

## Open Questions

- In trial rounds 5 and 6 the Painter sent the same batch of tool calls twice within one turn. History across rounds does not address this. Watch for it in the next run. If it persists, a line in the instruction ("after your batch, stop and summarize; never resend the same calls") is the first thing to try. That fits within task 4.2's instruction work without changing the specs.
