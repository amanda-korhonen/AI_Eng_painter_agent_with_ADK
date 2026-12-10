# Spec Delta

## Purpose

Defines how the Painter and Critic agents work together in rounds to draw a lighthouse by the sea: their roles, how both see the actual rendered image, how feedback is handed over, when the process stops, and what gets logged.

## ADDED Requirements

### Requirement: Distinct Painter and Critic roles
The system SHALL run two framework-managed LLM agents. The Painter's instructions say it is drawing the subject prompt with tools. The Critic's instructions say it is evaluating visual output and must not draw. Both SHALL use the configured Lehmus Gemma 4 31B model.

#### Scenario: Critic cannot draw
- **WHEN** the Critic takes its turn
- **THEN** it has no drawing tools available and the canvas is unchanged by its turn

### Requirement: Fixed subject prompt
The Painter SHALL draw this subject: a lighthouse by the sea at dusk, with a red-and-white striped tower on dark rocks, a glowing lamp casting a yellow beam, waves in the sea, and a gradient evening sky. The README SHALL state the same subject prompt word for word.

#### Scenario: Subject reaches the Painter
- **WHEN** round 1 starts on a blank canvas
- **THEN** the Painter's instructions contain the lighthouse subject prompt

### Requirement: Round structure
One round SHALL be exactly the Painter's turn followed by the Critic's turn. Framework orchestration SHALL run the rounds, never an application-level loop that calls the agents or runner repeatedly.

#### Scenario: Order within a round
- **WHEN** a round runs
- **THEN** the Painter's events come before the Critic's events, and the round image is saved before the Critic evaluates

### Requirement: Painter sees the canvas
On every model call during its turn, the Painter SHALL receive the current canvas as an image part, including after its own tool calls within the same turn.

#### Scenario: Painter refines what it sees
- **WHEN** the Painter starts round 2
- **THEN** its model input contains the image of the canvas as round 1 left it

### Requirement: Critic evaluates the actual image
The Critic SHALL receive this round's saved canvas as an image part in its model input and SHALL base its evaluation on that image. It SHALL NOT receive the Painter's summary of the current round, so the Painter's self-description cannot influence the review; summaries from earlier rounds reach it only through the shared history.

#### Scenario: Image in Critic input
- **WHEN** the Critic is invoked in round N
- **THEN** its model request contains an inline PNG image part matching `round_N.png`

#### Scenario: Current summary hidden
- **WHEN** the Painter ends round N with a summary claiming the rocks are now irregular
- **THEN** the Critic's model request for round N contains no text from that summary

### Requirement: Structured actionable feedback
Every round, the Critic SHALL reply with a SCORES line rating each rubric element 0–2. Unless it stops the process, it SHALL also give three labeled sections: what works well, what should change, and specific suggestions for the next iteration (with locations or colors where relevant).

#### Scenario: Feedback format
- **WHEN** the Critic does not stop the process
- **THEN** its reply contains a SCORES line covering all eight rubric elements and the three labeled sections

#### Scenario: Scores on the stopping round
- **WHEN** the Critic stops the process
- **THEN** its reply still contains a SCORES line and a one-sentence reason for stopping

### Requirement: Stop rubric
The Critic SHALL score eight elements 0-2 (2 met, 1 partly met, 0 missing or wrong) against strict definitions the flat-shape tools can draw: tower (tapered, 3+ red stripes on white), cap (a black or very dark lantern housing at the top of the tower, wider than the top of the tower and clearly bigger than the lamp, so dark shows above the lamp and on both sides of it; the lamp is drawn on top of it), window (one small dark or lit-yellow window centered on the middle of the tower, about halfway up, clearly narrower than the tower), rocks (dark, several overlapping irregular shapes), lamp (bright spot drawn on the cap), beam (yellow wedge starting at the lamp), sea (6+ wave or foam marks spread across the sea), sky (sunset gradient of 4+ distinct color bands, blue to orange).

#### Scenario: Four-band sunset sky is accepted
- **WHEN** the sky shows four distinct horizontal bands going from deep blue to orange
- **THEN** the Critic scores sky 2 and does not ask for a smooth gradient

#### Scenario: Three-band sky is not enough
- **WHEN** the sky shows only three color bands
- **THEN** the Critic scores sky at most 1

#### Scenario: Sparse waves are not enough
- **WHEN** the sea has only three wave lines
- **THEN** the Critic scores sea at most 1

#### Scenario: Missing cap is caught
- **WHEN** the tower has its stripes and lamp but nothing dark above the lamp
- **THEN** the Critic scores cap 0 and does not stop

#### Scenario: Undersized cap
- **WHEN** the dark shape behind the lamp is no bigger than the lamp, with no dark visible above it
- **THEN** the Critic scores cap at most 1

#### Scenario: Off-center window
- **WHEN** the window sits near the top or the edge of the tower
- **THEN** the Critic scores window at most 1

### Requirement: Shared round history
After each round, the system SHALL record the round number, the Painter's summary, the Critic's critique and the Critic's scores, and SHALL keep only the 3 most recent rounds. Both agents' instructions SHALL include this history, oldest first, and state that the current image takes precedence over the history. The Critic's copy SHALL leave out the Painter's ELEMENTS coordinate lines, so the Critic judges where elements are from the image alone.

#### Scenario: History holds the last three rounds
- **WHEN** round 6 starts
- **THEN** both agents' instructions include the entries for rounds 3, 4 and 5 and no earlier rounds

#### Scenario: Critic history has no coordinate lists
- **WHEN** a recorded Painter summary ends with an ELEMENTS line
- **THEN** the Painter's instruction includes that line and the Critic's instruction does not

#### Scenario: Early rounds
- **WHEN** round 1 starts
- **THEN** both agents' instructions state that there is no history yet

### Requirement: Feedback reaches the Painter
The Critic's latest feedback SHALL be part of the Painter's input in the next round.

#### Scenario: Round 2 uses round 1 critique
- **WHEN** round 2's Painter turn starts
- **THEN** its instructions include the feedback text the Critic gave in round 1

### Requirement: Painter summary with element map
At the end of each turn, the Painter SHALL reply with a short summary of what it changed, followed by an ELEMENTS line listing each drawn element with its approximate coordinates (for example tower x-range and y-range, stripe y-ranges, lamp centre, beam vertices, sky band y-ranges).

#### Scenario: Summary format
- **WHEN** the Painter's turn ends
- **THEN** its final reply contains a change summary and an ELEMENTS line with coordinates for each element it has drawn

### Requirement: Stopping
The run SHALL end when the Critic invokes the framework's loop-exit tool, or after 30 rounds, whichever comes first. The Critic itself SHALL decide to stop. It SHALL call the exit tool when every rubric element scores 2, or when the history shows no score improving over the last 2 rounds and every element scores at least 1.

#### Scenario: All elements good enough
- **WHEN** the Critic scores all eight rubric elements 2
- **THEN** it calls the exit tool in that round

#### Scenario: Plateau
- **WHEN** the history shows the same or lower scores for the last 2 rounds and the current scores are all at least 1
- **THEN** the Critic calls the exit tool, stating that progress has plateaued

#### Scenario: Not yet good enough
- **WHEN** any element scores 0
- **THEN** the Critic does not call the exit tool

#### Scenario: Critic stops early
- **WHEN** the Critic calls the exit tool in round 7
- **THEN** no round 8 runs and seven round images exist

#### Scenario: Round cap
- **WHEN** the Critic never calls the exit tool
- **THEN** the run ends after round 30 with thirty round images

### Requirement: Conversation log
The system SHALL print each agent's text output and tool calls to the console, labeled with agent name and round, and SHALL write the same full transcript to a log file in the output directory.

#### Scenario: Log after a run
- **WHEN** a run finishes
- **THEN** the log file contains every Painter tool call and every Critic reply, in order

### Requirement: Secrets from environment
The model ID, API base URL and API key SHALL be read from environment variables, which may be loaded from a `.env` file. They SHALL NOT appear in source code, logs or committed files. A missing key SHALL fail fast with a clear message.

#### Scenario: Missing API key
- **WHEN** the program starts without `LEHMUS_API_KEY` set
- **THEN** it exits before any model call with a message naming the missing variable
