---
name: Studio
description: Plain white, quiet and dense. Inter type, one blue accent, softly rounded.
colors:
  background: "#ffffff"
  surface: "#f5f5f4"
  text: "#1c1c1a"
  text-muted: "#6b6b66"
  border: "#e4e4e0"
  primary: "#1f4fd1"
  on-primary: "#ffffff"
  error: "#c62828"
typography:
  display: { fontFamily: Inter, fontSize: 48px, fontWeight: 600, lineHeight: 1.1, letterSpacing: -0.02em }
  heading: { fontFamily: Inter, fontSize: 24px, fontWeight: 600, lineHeight: 1.25 }
  body: { fontFamily: Inter, fontSize: 16px, fontWeight: 400, lineHeight: 1.5 }
  small: { fontFamily: Inter, fontSize: 13px, fontWeight: 400, lineHeight: 1.4 }
  code: { fontFamily: JetBrains Mono, fontSize: 14px, fontWeight: 400, lineHeight: 1.5 }
spacing: { xs: 4px, sm: 8px, md: 16px, lg: 24px, xl: 40px, xxl: 64px }
rounded: { sm: 4px, md: 8px, lg: 12px, full: 9999px }
components:
  button-primary: { backgroundColor: "{colors.primary}", textColor: "{colors.on-primary}", typography: "{typography.body}", rounded: "{rounded.md}", padding: 12px 20px }
  button-secondary: { backgroundColor: "{colors.surface}", textColor: "{colors.text}", typography: "{typography.body}", rounded: "{rounded.md}", padding: 12px 20px }
  input: { backgroundColor: "{colors.background}", textColor: "{colors.text}", rounded: "{rounded.md}", padding: 10px 12px }
  card: { backgroundColor: "{colors.surface}", rounded: "{rounded.lg}", padding: "{spacing.lg}" }
---

# Studio

## Overview

Calm and dense, for someone who has Earmark open every day. Nothing competes with the article.

## Colors

- Text is `text` on `background`. Secondary text is `text-muted`.
- `primary` is for the one main action on a screen and for links. Never decoration.
- `error` is only for errors and destructive actions.
- Never write a hex value in a component. Use the token.

## Typography

- `body` for running text, `small` for labels and captions, `heading` for section titles.
- `display` once per page at most.
- Two weights only: 400 and 600.

## Spacing and layout

- Every margin, padding and gap comes from the spacing scale.
- Gaps between siblings are equal. Related things sit closer than unrelated ones.

## Shapes

- Buttons and inputs use `rounded.md`. Cards use `rounded.lg`.
- A rounded element inside another uses a smaller radius.

## Components

- Use the existing button, input and card before you make a new one.
- Every control has hover, focus, pressed and disabled states. Focus is always visible.
- One primary button per view.

## Voice

- Sentence case for every heading, label and button.
- Buttons say what happens: "Save changes", not "Submit".
- Errors say what went wrong and what to do next.
- Plain words. No exclamation marks.

## Don't

- Don't add a colour, font size, spacing value or radius that is not in this file. If one is missing, ask, then add it here.
- Don't separate sections with shadows. Use space or a border.
