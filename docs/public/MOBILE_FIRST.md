# Mobile-first layout

Stride is currently a responsive web app. Python, SQLite and Ollama continue to run locally. Existing private network access is unchanged. This increment adds no paid service or native application framework.

## Layout ownership

- `frontend/src/components/training/tokens.css` defines shared page gutters, sidebar width and bottom-navigation space.
- `frontend/src/components/training.css` defaults to the narrow shell, bottom navigation, stacked forms and one-column workout flow. At 768px it adds space and columns; at 1024px it changes to a desktop sidebar; at 1280px the editor can use two exercise columns.
- Progress, dashboard, conversation and review styles default to narrow layouts and add columns through minimum-width queries.
- `frontend/src/base.css` keeps page sizing and text adjustment consistent. The viewport permits safe-area insets without disabling user zoom.

Touch targets and form text stay usable instead of shrinking the whole page. Native controls retain their semantics. Space below content accounts for fixed navigation and the rest timer. Localized containment for the iPhone Progress controls remains in place; the document does not hide horizontal overflow globally.

## Verification and limits

The isolated layout inspection covers Workouts, History, Progress with the measurement form expanded, Agent with a pending proposal, routine editing, a live workout, and history details. It runs with synthetic records at 320, 375, 390, 430, 768, 1024 and 1440 CSS pixels.

The inspection checks document width, visible mobile form font sizes and Send placement above fixed navigation. Screenshots are inspected for phone and desktop layouts. These are layout checks, not Python behavior tests or model evaluations. Physical iPhone keyboard, standalone safe areas, orientation and real browser zoom still require device validation.
