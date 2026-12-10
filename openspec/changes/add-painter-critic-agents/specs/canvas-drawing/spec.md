# Spec Delta

## Purpose

Provides the 200x200 digital canvas that the Painter draws on, the multi-pixel drawing operations it can call, and the per-round PNG snapshots that show the artwork progressing.

## ADDED Requirements

### Requirement: Fixed-size canvas
The system SHALL keep exactly one RGB canvas per run, 200 pixels wide and 200 pixels high, starting as solid white.

#### Scenario: Fresh run starts blank
- **WHEN** a new run starts
- **THEN** the canvas is 200x200 and every pixel is white (255, 255, 255)

### Requirement: Multi-pixel drawing tools
The Painter SHALL have at least three distinct drawing tools, each affecting many pixels per call: a filled rectangle, a filled ellipse, a line with a given thickness, and a filled polygon. Every tool SHALL take integer pixel coordinates and a color given as a hex string, either `#rrggbb` such as `#1e90ff` or `#rrggbbaa` whose last two digits set opacity (`00` transparent, `ff` opaque). A translucent color SHALL blend with the pixels beneath it.

#### Scenario: Rectangle fills its area
- **WHEN** the Painter draws a rectangle from (10, 10) to (49, 29) with color `#ff0000`
- **THEN** every pixel inside that box is red and the tool reports success

#### Scenario: Polygon fills its outline
- **WHEN** the Painter draws a polygon with points (100,20), (120,60), (80,60) and color `#ffff00`
- **THEN** the pixel at (100, 45) is yellow

#### Scenario: Thick line covers its width
- **WHEN** the Painter draws a line from (0, 100) to (199, 100) with width 5
- **THEN** pixels at (50, 98) through (50, 102) take the line color

#### Scenario: Translucent color blends
- **WHEN** the Painter draws a rectangle with color `#ff000080` on the white canvas
- **THEN** the pixels inside are a blend of red and white, about (255, 127, 127), not pure red

### Requirement: Tool input validation
A drawing tool SHALL NOT crash the run on bad input. Invalid colors, non-numeric coordinates, polygons with fewer than three points, and non-positive line widths SHALL return an error message the model can read, and the canvas SHALL stay unchanged. Coordinates outside 0–199 SHALL be clipped to the canvas. A color wrapped in quote characters or whitespace (for example `"#ffffff"`) SHALL be accepted as the color inside.

#### Scenario: Bad color is rejected
- **WHEN** the Painter calls a tool with color `blue-ish`
- **THEN** the tool returns an error describing both accepted formats (`#rrggbb`, `#rrggbbaa`) and the canvas does not change

#### Scenario: Quoted color is accepted
- **WHEN** the Painter calls a tool with color `"#FFFFFF"` (quotes included in the string)
- **THEN** the tool draws in white and reports success

#### Scenario: Out-of-bounds shape is clipped
- **WHEN** the Painter draws a rectangle from (-50, 180) to (250, 260)
- **THEN** only the in-bounds part (rows 180–199) is painted and no error is raised

### Requirement: Canvas rendered as PNG for vision input
The system SHALL encode the current canvas as PNG bytes so it can be sent to the model as an image, not as a text description.

#### Scenario: PNG round-trips
- **WHEN** the canvas is encoded to PNG and decoded again
- **THEN** the decoded image is 200x200 and pixel-identical to the canvas

### Requirement: One saved image per round
After the Painter's turn in each round, the system SHALL save the canvas as `round_NNN.png` (three-digit, 1-based round number) in the output directory, so that each round leaves exactly one image file.

#### Scenario: Three rounds produce three files
- **WHEN** a run completes three rounds
- **THEN** the output directory has `round_001.png`, `round_002.png` and `round_003.png`, each a valid 200x200 PNG
