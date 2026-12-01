---
version: alpha
name: CodeLens
description: A local repository and Python execution workbench.
colors:
  canvas: "#040405"
  surface: "#141416"
  code-well: "#0B0B0D"
  ink: "#FFFFFF"
  soft: "#D1D1D1"
  muted: "#A1A1A6"
  primary: "#3D943D"
  primary-mid: "#1F6E1D"
  primary-deep: "#0C3F09"
  accent: "#79F181"
  highlight: "#F3C969"
  alarm: "#FF6B6B"
typography:
  heading:
    fontFamily: "Urbanist, sans-serif"
    fontSize: 2.5rem
    fontWeight: 300
    lineHeight: 1.1
  body:
    fontFamily: "Urbanist, sans-serif"
    fontSize: 1rem
    fontWeight: 400
  label:
    fontFamily: "Urbanist, sans-serif"
    fontSize: 0.82rem
    fontWeight: 300
  code:
    fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: 0.8rem
    fontWeight: 500
rounded:
  control: 12px
  card: 16px
  panel: 24px
spacing:
  graph-toolbar: 12px
  graph-column-gap: 124px
  graph-card-gap: 18px
components:
  workbench:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.ink}"
  workspace-header:
    textColor: "{colors.ink}"
    typography: "{typography.heading}"
  primary-button:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
  route-panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.soft}"
    rounded: "{rounded.panel}"
  graph-panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
  graph-toolbar:
    padding: "{spacing.graph-toolbar}"
  graph-status:
    textColor: "{colors.soft}"
  node-card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
  focus-card:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
  imports-legend-swatch:
    backgroundColor: "{colors.accent}"
  imported-by-legend-swatch:
    backgroundColor: "{colors.soft}"
  other-imports-legend-swatch:
    backgroundColor: "{colors.muted}"
  walkthrough-link:
    backgroundColor: "{colors.highlight}"
  file-panel:
    backgroundColor: "{colors.code-well}"
    textColor: "{colors.soft}"
    typography: "{typography.code}"
    rounded: "{rounded.panel}"
  trace-editor:
    backgroundColor: "{colors.code-well}"
    textColor: "{colors.soft}"
    typography: "{typography.code}"
  exception-step:
    backgroundColor: "{colors.alarm}"
    textColor: "{colors.ink}"
---

## Overview

CodeLens helps a learner find an implementation in a real repository or follow a Python trace. Keep the graph and trace as the main visual elements. The interface is dark throughout, so the graph, the source and the trace read as lit objects on a quiet page.

## Colors

The page is near-black with a faint 24px dot grid and soft green glows behind the content. Panels and cards are glass: a translucent white gradient from 10% to 2%, a 1px border at 12% white, a brighter top edge, and a background blur. The token `surface` is the opaque fallback Streamlit widgets use.

Green carries action and focus. The primary button and the focus card use a gradient from `primary` through `primary-mid` to `primary-deep`. The brighter `accent` marks imports, the active source line, and keyboard focus. Gold (`highlight`) is reserved for what the walkthrough reveals at the current hop. Red (`alarm`) is reserved for a step that raises an exception.

Link style is always relative to the focus file, and each kind differs by stroke as well as color:

- Imports of the focus are solid `accent` with a soft glow.
- Importers of the focus are dashed `soft` gray.
- Other imports are a thin solid gray at about 25% opacity. They brighten when either end is hovered or focused.
- Links revealed at the current walkthrough hop are solid `highlight`. Links from earlier hops return to their normal style.

## Typography

Urbanist is the interface typeface, in weights 300 to 600. Its font files are bundled in `web/fonts` and served locally, so the app needs no network for type. Headings and labels are light (300), body text and controls regular (400), and emphasis medium (500).

Reserve monospace for file names, paths, identifiers, source lines and runtime values. The stack names JetBrains Mono first but does not bundle it, so most machines show the system monospace.

## Layout

The repository page reads top to bottom: the repository source, the repository name with one line of counts, then the question bar. After a question, a route panel sits to the left of the file views. It shows who chose the route, the ordered route files, the chosen view, and the search matches. It is titled "Qwen route" only when the model answered. The main column holds Focus file, File view, and the chosen view.

The dependency graph is layered left to right. Every import points from one column to a column further right, so importers of a file sit to its left and its imports to its right. Columns are ordered to reduce crossings. A link that skips a column runs through a lane in the gap between cards, and links into the same file share a lane. A link that closes an import cycle is the one exception and runs back, set slightly lower than the forward link.

Card detail follows graph size. Up to eight nodes get detailed cards with the language, line count, declaration count and up to two declaration names. The focus card adds a short source preview and buttons for the Source and Symbols views. Nine to twelve nodes, walkthroughs and folder graphs use name-and-place cards. Larger graphs use name-only cards. The graph fits itself to its panel after every render and resize, and the panel's height follows the graph. Fit all and Reset view both return to that fitted view.

## Motion

Reveal dependencies one hop at a time during the walkthrough, and briefly animate new connections or recorded calls. Animate changed runtime values in response to playback. Respect reduced-motion preferences and keep keyboard focus visible: focused controls and cards get a 2px outline, `accent` green on dark surfaces and white on the green focus card.

## Components

The repositories and execution pages share a light heading with the product name above it. The graph pairs its canvas with a legend for each link style and connection counts. The Source and Symbols views share a file panel with a title bar naming the file, its language and its folder. Source marks its first line when that line starts a declaration.

The trace pairs the highlighted source line with the frame data and output at that step. A step that raises an exception turns the line highlight, the heading and the timeline red and names the exception, so it stands apart from an ordinary line step.
