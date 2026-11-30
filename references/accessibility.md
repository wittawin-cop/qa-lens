# Accessibility beyond axe

axe-core finds about a third of WCAG problems automatically. The rest need a person.
Spend 5–10 minutes per key page on these (WCAG 2.2 AA):

**Keyboard (SC 2.1.1, 2.4.3, 2.4.7, 2.4.11)**
- Tab through the page: every control reachable, in a sensible order, nothing trapped.
- The focus ring is always visible and not hidden behind sticky headers or docks.
- Dialogs: focus moves in, Esc closes, focus returns to the button that opened it.
- Custom widgets (chips, cards as buttons, sliders, color pickers) work with Enter/Space/arrows.

**Names and states (SC 1.1.1, 1.3.1, 4.1.2)**
- Icon-only buttons have a name; images that carry meaning have alt text.
- Selected / pressed / expanded states are exposed (`aria-pressed`, `aria-selected`, `aria-expanded`).
- Form errors are announced and tied to the field, not only shown in red.

**Visual (SC 1.4.3, 1.4.10, 1.4.11, 1.4.12)**
- Text contrast 4.5:1 (3:1 for large text); UI component and focus contrast 3:1.
- At 320px width (or 400% zoom) the page reflows without sideways scrolling.
- Increase letter/line spacing: nothing gets cut off.

**Motion and time (SC 2.2.1, 2.3.3)**
- Auto-playing animation can be paused; respects `prefers-reduced-motion`.
- Timeouts (sessions, OTPs) warn before expiry.

**Thai and bilingual pages**
- `lang` matches the visible language and changes with the language toggle.
- Thai text is not broken mid-syllable or clipped (vowels above/below the line).
- Translated pages leave no untranslated labels, placeholders or error messages.

**Target size (SC 2.5.8)**: interactive targets at least 24×24 CSS px or spaced apart.

Log with category `Accessibility` and the SC number in `oracle`.
