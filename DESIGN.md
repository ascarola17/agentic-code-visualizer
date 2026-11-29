---
version: alpha
name: CodeLens
description: A local repository and Python execution workbench.
colors:
  canvas: "#F5F8F6"
  surface: "#FFFFFF"
  ink: "#172B24"
  muted: "#4A665B"
  primary: "#176455"
  node-hover: "#E0F2E8"
  terminal: "#102923"
  terminal-text: "#E3F0E8"
  incoming: "#945728"
  outgoing: "#18705C"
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

Use the pale canvas behind white work surfaces. Green marks the current focus and primary actions. Incoming links use a brown dashed stroke, and outgoing links use a solid green stroke. Labels reinforce both directions.

## Typography

Use the app's sans-serif for instructions and controls. Reserve monospace for source lines, paths, identifiers, and runtime values. Keep the active line and the focused node legible at a glance.

## Layout

Keep source and search controls above the graph. Fit all shows the current neighborhood. Spread crowded folder layers across the available width so desktop overview labels stay legible. On narrow screens, Reset view returns to a readable zoom centered on the focused node.

## Motion

Animate changed runtime values in response to playback. Respect reduced-motion preferences and keep keyboard focus visible.

## Components

The repositories and execution pages share a compact header. The graph pairs its canvas with a directional legend and connection counts. The trace pairs the highlighted source line with the frame data and output at that step.
