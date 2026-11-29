---
version: alpha
name: CodeLens
description: A local repository and Python execution workbench.
colors:
  canvas: "#F4F8FB"
  surface: "#FFFFFF"
  ink: "#12202F"
  muted: "#405B71"
  primary: "#176B71"
  node-hover: "#DDF2EF"
  terminal: "#17324D"
  terminal-text: "#EDF5FA"
  incoming: "#F26B5B"
  outgoing: "#2BA6A8"
  highlight: "#F3C969"
typography:
  heading:
    fontSize: 2.75rem
    fontWeight: 730
    lineHeight: 1.06
  code:
    fontFamily: "ui-monospace, Consolas, monospace"
    fontSize: 0.85rem
rounded:
  control: 8px
  panel: 15px
spacing:
  graph-toolbar: 0.9rem
components:
  workbench:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.ink}"
  workspace-header:
    backgroundColor: "{colors.terminal}"
    typography: "{typography.heading}"
  graph-toolbar:
    padding: "{spacing.graph-toolbar}"
  graph-status:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.muted}"
  node-preview:
    backgroundColor: "{colors.node-hover}"
  incoming-legend-swatch:
    backgroundColor: "{colors.incoming}"
  outgoing-legend-swatch:
    backgroundColor: "{colors.outgoing}"
  primary-button:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
  walkthrough-pulse:
    backgroundColor: "{colors.highlight}"
  graph-panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
  trace-editor:
    backgroundColor: "{colors.terminal}"
    textColor: "{colors.terminal-text}"
    typography: "{typography.code}"
---

## Overview

CodeLens helps a learner find an implementation in a real repository or follow a Python trace. Keep the graph and trace as the main visual elements.

## Colors

The Stage 1 slide deck supplies the navy canvas, white and mint cards, teal, coral, and gold. Use navy for the graph stage and code, mint for focused nodes, and gold for the active line and newly revealed links. Incoming links use a dashed coral stroke. Outgoing links use a solid teal stroke. Labels reinforce both directions.

## Typography

Use the app's sans-serif for instructions and controls. Reserve monospace for source lines, paths, identifiers, and runtime values. Keep the active line and the focused node legible at a glance.

## Layout

Keep source and search controls above the graph. Fit all shows the current neighborhood. Spread crowded folder layers across the available width so desktop overview labels stay legible. On narrow screens, Reset view returns to a readable zoom centered on the focused node.

## Motion

Reveal dependencies one hop at a time during the walkthrough, and briefly animate new connections or recorded calls. Animate changed runtime values in response to playback. Respect reduced-motion preferences and keep keyboard focus visible.

## Components

The repositories and execution pages share a compact header. The graph pairs its canvas with a directional legend and connection counts. The trace pairs the highlighted source line with the frame data and output at that step.
