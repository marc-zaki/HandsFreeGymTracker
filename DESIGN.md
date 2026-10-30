---
name: Hands-Free Gym Tracker
description: A phone propped on the gym floor that you never touch; read from 1 m or 2.5 m.
colors:
  onyx: "#0b0c0e"
  surface: "#17191d"
  foreground: "oklch(0.97 0.004 250)"
  muted: "oklch(0.78 0.012 250)"
  line: "oklch(0.42 0.012 250)"
  ready-green: "oklch(0.83 0.19 150)"
  adjust-amber: "oklch(0.84 0.16 78)"
  fault-red: "oklch(0.68 0.21 25)"
  listening-cyan: "oklch(0.85 0.13 205)"
  speaking-blue: "oklch(0.68 0.17 258)"
typography:
  far-hero:
    fontFamily: "Barlow Condensed, Barlow, sans-serif"
    fontSize: "300px"
    fontWeight: 700
    lineHeight: 0.82
  far-display:
    fontFamily: "Barlow Condensed, Barlow, sans-serif"
    fontSize: "140px"
    fontWeight: 700
    lineHeight: 0.86
  far-text:
    fontFamily: "Barlow Condensed, Barlow, sans-serif"
    fontSize: "100px"
    fontWeight: 600
    lineHeight: 0.92
  near-value:
    fontFamily: "Barlow Condensed, Barlow, sans-serif"
    fontSize: "112px"
    fontWeight: 600
    lineHeight: 0.9
  near-title:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "56px"
    fontWeight: 600
    lineHeight: 1.02
    letterSpacing: "-0.015em"
  near-body:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "40px"
    fontWeight: 500
    lineHeight: 1.1
rounded:
  cell: "12px"
  target: "20px"
  card: "32px"
  pill: "999px"
spacing:
  edge: "8px"
  gutter: "28px"
  gap: "14px"
components:
  gesture-pill:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.foreground}"
    typography: "{typography.near-body}"
    rounded: "{rounded.pill}"
    height: "96px"
  gesture-pill-confirmed:
    backgroundColor: "{colors.ready-green}"
    textColor: "{colors.onyx}"
  point-target:
    textColor: "{colors.listening-cyan}"
    rounded: "{rounded.target}"
    size: "72px"
  exercise-card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.card}"
    padding: "24px"
  mic-orb-listening:
    backgroundColor: "{colors.listening-cyan}"
    textColor: "{colors.onyx}"
    size: "72px"
  mic-orb-speaking:
    backgroundColor: "{colors.speaking-blue}"
    textColor: "{colors.foreground}"
    size: "72px"
  correction-band-fault:
    backgroundColor: "{colors.fault-red}"
    textColor: "{colors.onyx}"
    typography: "{typography.far-text}"
    rounded: "{rounded.card}"
---

# Design System: Hands-Free Gym Tracker

Source of truth: `app/src/styles.css` (`:root` tokens). Rationale: `Phase_1/HCI_Phase_I.pdf` §1.3–1.4.

## Overview

**North star: The Scoreboard.** Huge condensed numbers on black, a handful of signal colours, everything readable from across the room in under a second. The phone sits on the floor or a bench and is never touched; the user glances at it mid-rep, out of breath, from 1 m or 2.5 m. The interface is dark for glare and battery, loud where it must be read and silent everywhere else. Anti-reference: a fitness dashboard of cards, charts and small labels.

## Colors

One colour, one meaning, everywhere. The screen edge repeats the current state so it can be caught from the corner of the eye.

| Token | Meaning | Used for |
|---|---|---|
| ready-green | Ready, confirmed, correct | In zone, accepted answer, clean rep, focused card |
| adjust-amber | Adjust position, check this value | Step back/in, unsure answer (60–85 %), "Go lower", pause |
| fault-red | Form fault, failed input | "Knees out", answer not understood |
| listening-cyan | The app is listening or tracking | Mic orb, scanning, rest timer, skeleton in 02 |
| speaking-blue | The app is speaking (mic closed) | Mic orb while a line plays |
| onyx / surface | Background and raised surfaces | Screen, cards, pills |
| foreground / muted / line | Text, secondary text, inactive marks | Copy, labels, empty dots and tracks |

Colour is never the only signal: faults also carry an icon, a label and (on the review strip) a symbol, because about 1 in 12 men have red-green colour deficiency.

## Typography

Two families: **Barlow Condensed** for numbers and far text (narrow, so big sizes still fit 393 px), **Barlow** for near titles and body. Self-hosted via `@fontsource`.

Two scales only, chosen so capital letters subtend about 16.6 arcminutes at their reading distance (ANSI/HFES 100 minimum is 16):

- **Far (2.5 m):** hero 300 · display 140 · text 100. At most two words on screen; the rest is spoken.
- **Near (1 m):** value 112 · title 56 · body 40. Nothing smaller than 40 in the app UI.

The value being confirmed is always the largest thing on its screen. Numerals are tabular.

## Layout

A single portrait column at 393 × 852 (iPhone 16 points; 1 pt = 1 CSS px), 8 px state edge plus a 20 px inner gutter. Each screen is one task: a top bar (step bar or title on the left, mic orb on the right), the content, and gesture pills pinned to the bottom. Far screens centre their content. On short viewports the flexible middle (figure, replay) shrinks first; titles, values and pills keep their size.

Near/far is a layout switch, not a breakpoint: far beyond 1.8 m, near within 1.4 m, each held 1 s.

## Elevation & Depth

Flat and tonal. Surfaces step from onyx to surface; nothing floats. The only shadow belongs to the desktop phone frame, which is presentation, not app UI.

## Shapes

- **Pill = a gesture to make** (thumbs up, "Next set"). Always icon + the word you could say instead.
- **Rounded rectangle = a target to point at and hold** (Play, picker arrows, the focused exercise card).
- **Circles = status** (mic orb, rep dots, dwell and rest rings).

## Components

- **Mic orb** (72 px): idle (mic off, grey), listening (cyan, breathing ring), processing, speaking (blue, speaker icon), error (red for 1.2 s).
- **State edge**: 8 px border on the whole screen in the state colour; flashes thicker and brighter for ~0.4 s when an input registers.
- **Gesture pill** (96 px tall): surface with 3 px line border; confirmed fills green and scales 1.04; rejected fades.
- **Dwell ring**: arms after 300 ms still, fills over 2 s, drains on cancel.
- **Correction band** (04): full-width, red or amber, icon in a ring + two-word label at far-text size; covers the orb while shown, on screen at least 1.5 s.
- **Rep dots / rep strip**: one per rep, coloured by result; the strip adds a symbol for flagged reps.
- **Exercise card** (02): stick-figure pose, name, facing direction; the focused card is outlined green and is the point-and-hold target.

## Do's and Don'ts

- **Do** keep far screens to two words; speak the rest (every line is a recorded clip in `app/public/voice/`).
- **Do** pair every colour signal with an icon or label.
- **Do** give every registered input a tick sound and edge pulse; give ignored inputs nothing.
- **Don't** add text below 40 px on near screens or below 100 px on far screens.
- **Don't** introduce a new colour or reuse one for a second meaning.
- **Don't** depend on hand gestures on far screens; at 2.5 m a hand is a few dozen pixels.
- **Don't** add cards, charts or small labels to fill space; empty black is fine.
