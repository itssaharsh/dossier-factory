# User interface standard

Applies to every screen a specification asks for. The gate checks it with `tools/uiaudit.py` at 375 and 1280
pixels wide, signed out and signed in, through every state the specification names. A visible defect is a
rejection.

## Must
1. **Every state the specification names is reachable and distinct**: loading or in-progress, empty, error,
   not found, success, and any partial or uncertain state. Each has its own visible wording, never a blank area.
2. **No horizontal scroll at 375 px.** Long values wrap or truncate with the full value available on focus or
   hover. Tables become stacked rows on narrow screens.
3. **Signed-in and signed-out navigation are exclusive.** When a control is hidden with the `hidden` attribute,
   no CSS rule may show it again (add `[hidden] { display: none !important; }`).
4. **Labels and names**: every input has a visible label tied to it; every button and link has an accessible
   name; icons that carry meaning have text.
5. **Keyboard**: every action works with the keyboard; focus is always visible (a 2 px outline with offset);
   focus moves to new content or errors after an action.
6. **Contrast**: body text at least 4.5:1, large text and controls at least 3:1, in every state.
7. **Feedback**: a pending action shows that it is pending and cannot be sent twice; a failed action says what
   failed and how to retry; the latest answer always wins over an older one that arrives late.
8. **Self-contained**: no external fonts, scripts or styles at runtime; everything ships in the service.
9. **Readable data**: numbers and dates are formatted for people; provenance (where a value came from, when)
   sits next to the value it supports.

10. **Disagreement stays visible.** When the data holds competing values for one item, the main screen shows
    the chosen value and every competing value with its source, not only a link to them.
11. **Exact values.** When a specification says an element's text contains a value, the text holds that value
    exactly as the API returns it, beside any form formatted for people.
12. **Every field is shown.** Every field the API returns for an item appears on that item's screen, including
    optional ones a later version adds.

## Should
- One clear primary action per screen; secondary actions look secondary.
- A consistent 4 or 8 px spacing scale, one type scale with no more than four sizes, and a restrained palette:
  one accent colour plus neutrals, with status colours reserved for status.
- Lists show counts; empty lists say what would fill them.
- Copy is plain and specific: say what happened and what to do next.
