# Proposal

## Why

Assignment 3 asks for a multi-agent system built with Google ADK. In it, a Painter agent draws on a 200x200 canvas and a multimodal Critic agent reviews the rendered image, round after round, until the Critic stops or 30 rounds pass. The repository holds only setup files so far, so this change builds the whole system. The chosen subject is **a lighthouse by the sea**.

## What Changes

- Add a 200x200 RGB canvas with at least three multi-pixel drawing tools for the Painter: filled rectangle, filled ellipse, thick line and filled polygon. Every round is saved as `output/round_NNN.png`.
- Add a **Painter** `LlmAgent`. It draws the lighthouse subject with the tools. On every model call it sees the current canvas image, and it applies the Critic's latest feedback.
- Add a **Critic** `LlmAgent`. It receives the rendered PNG as an image part, gives structured feedback (what works, what to change, specific next steps), and ends the process with ADK's `exit_loop` tool.
- Give both agents a **shared memory of the last 3 rounds**: each entry holds the Painter's summary (including an ELEMENTS map of coordinates), the Critic's critique and the Critic's scores. A trial run of 10 rounds showed that without memory the Critic asked for the same sky fix 5 times, the Painter retried the same approaches, and the Painter painted over its own tower, causing regressions.
- Give the Critic a **concrete stop rubric**: eight subject elements scored 0–2, each defined in terms the flat-shape tools can actually draw. It writes the scores every round and calls `exit_loop` itself when all elements score 2, or when scores have plateaued for 2 rounds with no element below 1. In the trial run the Critic never stopped, because "no major flaws" was subjective and it demanded smooth gradients the tools cannot produce.
- Orchestrate the rounds with an ADK `LoopAgent` (`max_iterations=30`) that holds the `[painter, critic]` sub-agents. No manual Python loop calls the agents.
- Connect both agents to Lehmus AI Gemma 4 31B through `LiteLlm`. The model ID, base URL and API key are read from `.env`.
- Add an entry script that makes a single runner call, streams events to the console and writes the full Painter/Critic conversation to `output/conversation_log.txt`.
- Add `requirements.txt` with the pinned `google-adk==2.14.1` and `litellm==1.109.1`, plus Pillow for the canvas. Add a README covering the subject prompt, how to run it, the design pattern, the tool choices and observations.

## Capabilities

### New Capabilities
- `canvas-drawing`: The 200x200 canvas, the Painter's drawing tools (input validation, clipping to bounds), PNG rendering for model input, and saving one image per round.
- `painter-critic-loop`: The Painter and Critic agents, their roles and instructions, how each sees the image, how feedback is handed over, the shared 3-round history, the stop rubric and scores, how rounds are orchestrated and stopped (`LoopAgent` + `exit_loop`, 30-round cap), and the conversation log.

### Modified Capabilities
<!-- none: greenfield project -->

## Impact

- New code: `canvas.py`, `agents.py`, `main.py`, `test_canvas.py`, `requirements.txt` and a rewritten `README.md`.
- New dependencies: `google-adk==2.14.1`, `litellm==1.109.1` and `Pillow`. Requires Python 3.11 or newer.
- External: the Lehmus AI API is reachable only on the university network or VPN. Runs need `.env` with `LEHMUS_API_KEY` and the model ID, and `.env` is already gitignored.
- Out of scope: a web UI (`adk web` may still work, but nobody tests it), other subjects or a subject CLI flag, resuming a run, and image-quality metrics.
