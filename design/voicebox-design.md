# VoiceBox

Bold, opinionated, magazine-style.

## Overview

VoiceBox is a high-contrast editorial design system for opinion blogs and cultural commentary sites. It channels the energy of print magazines: massive headlines, stark black-and-white foundations, and a single aggressive red accent that punctuates like an exclamation mark. The density is intentionally mixed: bold, oversized headers create dramatic entries while compact body text maintains readability for long-form argument. Every element is flat and sharp, with borders doing all the structural work.

## Colors

### Brand Palette

| Token     | Hex       | Role                                         |
|-----------|-----------|----------------------------------------------|
| Primary   | `#0A0A0A` | Black: headings, primary UI, dominant tone   |
| Secondary | `#EF4444` | Red: accent, emphasis, editorial highlights  |
| Tertiary  | `#FAFAFA` | White: backgrounds, inverse text             |

### Surface Palette

| Token          | Hex       | Role                                 |
|----------------|-----------|--------------------------------------|
| Background     | `#FAFAFA` | Pure white page background           |
| Surface        | `#F5F5F5` | Card backgrounds, aside blocks       |
| Surface Raised | `#E5E5E5` | Hover backgrounds, pull-quote blocks |

### Content Palette

| Token          | Hex       | Role                                |
|----------------|-----------|-------------------------------------|
| Text Primary   | `#0A0A0A` | Headlines, body copy                |
| Text Secondary | `#525252` | Bylines, datelines, secondary prose |
| Text Tertiary  | `#A3A3A3` | Placeholders, disabled text         |

### Border Palette

| Token         | Hex       |
|---------------|-----------|
| Border Subtle | `#E5E5E5` |
| Border Medium | `#D4D4D4` |
| Border Strong | `#0A0A0A` |

### Semantic Colors

| Token   | Hex       |
|---------|-----------|
| Success | `#16A34A` |
| Warning | `#CA8A04` |
| Error   | `#EF4444` |
| Info    | `#0A0A0A` |

## Typography

### Font Stack

| Role             | Font                                                        |
|------------------|-------------------------------------------------------------|
| Display/Headings | Archivo Black, Impact, 'Arial Black', sans-serif            |
| UI/Body          | Work Sans, -apple-system, 'Segoe UI', Helvetica, sans-serif |
| Mono/Code        | Space Mono, 'Courier New', Consolas, monospace              |

### Type Scale

| Level      | Font          | Size | Weight | Line Height | Letter Spacing | Usage                        |
|------------|---------------|------|--------|-------------|----------------|------------------------------|
| Display    | Archivo Black | 56px | 400    | 1.05        | -0.03em        | Hero opinion headlines       |
| Headline   | Archivo Black | 38px | 400    | 1.1         | -0.02em        | Article titles               |
| Subhead    | Archivo Black | 24px | 400    | 1.2         | -0.01em        | Section breaks               |
| Body Large | Work Sans     | 20px | 400    | 1.65        | 0              | Lede paragraphs, pull quotes |
| Body       | Work Sans     | 16px | 400    | 1.7         | 0              | Default article text         |
| Body Small | Work Sans     | 14px | 400    | 1.6         | 0              | Sidebar, related links       |
| Caption    | Work Sans     | 12px | 500    | 1.5         | 0.01em         | Photo credits, timestamps    |
| Overline   | Work Sans     | 11px | 700    | 1.4         | 0.12em         | Section labels, rubrics      |
| Code       | Space Mono    | 14px | 400    | 1.6         | 0              | Inline code, embeds          |

## Spacing

| Property                   | Value                         |
|----------------------------|-------------------------------|
| Base unit                  | 8px                           |
| Scale                      | 4, 8, 16, 24, 32, 48, 64, 96  |
| Component padding, small   | 8px                           |
| Component padding, medium  | 16px                          |
| Component padding, large   | 32px                          |
| Section spacing, mobile    | 48px                          |
| Section spacing, tablet    | 64px                          |
| Section spacing, desktop   | 96px                          |

## Border Radius

| Token  | Value  | Usage                         |
|--------|--------|-------------------------------|
| None   | 0px    | All elements, the default     |
| Small  | 0px    | Not used                      |
| Medium | 0px    | Not used                      |
| Large  | 0px    | Not used                      |
| XL     | 0px    | Not used                      |
| Full   | 9999px | Author avatar thumbnails only |

Sharp, square edges are mandatory across every component. The magazine aesthetic demands geometric precision.

## Shadows

**Philosophy:** VoiceBox is completely flat with borders. Hierarchy comes from weight, scale, and black-white contrast, never from elevation.

All shadow levels (subtle, medium, large, overlay) are `none`.

**Special, Focus Ring:** `0 0 0 2px #FAFAFA, 0 0 0 4px #0A0A0A`, a stark black focus indicator.

**Special, Red Underline:** A 3px bottom border in `#EF4444` used as a highlight accent on featured articles and active nav items.

## Components

### Buttons

**Primary**: background `#0A0A0A`, text `#FAFAFA`, border `2px solid #0A0A0A`, padding 10px 24px, Work Sans 14px weight 700 uppercase, letter spacing 0.06em, radius 0. Hover: background and border `#EF4444`. Active: background and border `#DC2626`.

**Secondary**: transparent background, text `#0A0A0A`, border `2px solid #0A0A0A`, same type and padding. Hover: background `#0A0A0A`, text `#FAFAFA`. Active: background `#262626`.

**Ghost**: transparent, no border, text `#0A0A0A`, same type and padding. Hover: text `#EF4444`. Active: text `#DC2626`.

**Destructive**: background and border `#EF4444`, text `#FAFAFA`. Hover: `#DC2626`. Active: `#B91C1C`.

**Sizes:** Small 6px 16px / 12px, Medium 10px 24px / 14px, Large 14px 32px / 16px.

**Disabled:** Opacity 0.35, cursor not-allowed, no hover transition.

### Cards

**Default**: background `#FAFAFA`, border `2px solid #E5E5E5`, radius 0, padding 24px, no shadow. Hover: border `#0A0A0A`.

**Elevated**: background `#FAFAFA`, top border `4px solid #EF4444`, other borders `2px solid #E5E5E5`, radius 0, padding 24px, no shadow.

### Inputs

**Text input**: height 44px, background `#FAFAFA`, border `2px solid #D4D4D4`, radius 0, padding 8px 14px, Work Sans 14px weight 400, text `#0A0A0A`, placeholder `#A3A3A3`. Focus: border `#0A0A0A` with the focus ring. Error: border `#EF4444`. Disabled: background `#F5F5F5`, opacity 0.5.

**Label:** Work Sans 12px weight 700, `#0A0A0A`, uppercase, letter spacing 0.06em, 6px below.

**Helper text:** Work Sans 12px weight 400, `#525252`, 4px above. Error helper `#EF4444`.

### Chips

**Filter chip**: transparent, border `2px solid #D4D4D4`, radius 0, padding 4px 14px, Work Sans 12px weight 700 uppercase, letter spacing 0.04em, text `#525252`. Selected: background `#0A0A0A`, text `#FAFAFA`, border `#0A0A0A`.

**Status chip**: padding 4px 12px, Work Sans 11px weight 700 uppercase, letter spacing 0.06em, radius 0. Success `#F0FDF4` / `#16A34A`, warning `#FEFCE8` / `#CA8A04`, error `#FEF2F2` / `#EF4444`, each with a 2px border in its text colour.

### Lists

**Default list item**: padding 14px 0, bottom border `1px solid #E5E5E5`, Work Sans 16px weight 400, text `#0A0A0A`, secondary text `#A3A3A3` 12px. Hover background `#F5F5F5`, active `#E5E5E5`. Leading element: 20px icon in `#0A0A0A`.

### Checkboxes and radio buttons

18px, border `2px solid #0A0A0A`, background `#FAFAFA` (checkboxes square, radios round). Checked: `#0A0A0A` with a `#FAFAFA` mark (radios: an 8px black dot). Hover background `#F5F5F5`, the focus ring, disabled opacity 0.35. Label Work Sans 14px, 10px to the left.

### Tooltips

Background `#0A0A0A`, text `#FAFAFA`, Work Sans 12px weight 600, padding 8px 14px, radius 0, max width 220px, 6px arrow, 250ms delay in, none out, no shadow.

## Do's and Don'ts

1. **Do** make headlines massive and unapologetic: Archivo Black at 38px and up demands attention.
2. **Don't** use red (`#EF4444`) for more than one element per viewport. It is a scalpel, not a paintbrush.
3. **Do** use thick 2px borders for interactive elements to maintain the editorial weight.
4. **Don't** introduce rounded corners or soft shadows. VoiceBox is angular and assertive.
5. **Do** use pull quotes styled with a left `4px solid #EF4444` border and Body Large italic.
6. **Don't** use more than three type sizes on a single page: headline, body, caption is the standard.
7. **Do** set overline category labels in uppercase Work Sans to establish section identity.
8. **Do** maintain stark black-on-white contrast. The palette is intentionally limited.
9. **Don't** add decorative imagery, gradients, or background textures that dilute the typographic focus.
10. **Do** use the red accent on hover states for primary buttons to create a visceral interaction cue.
