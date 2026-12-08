# AI Implementation Agent Rules

You are implementing the Internal AI Platform.

## Mandatory

Before modifying code:

1. Read REQUIREMENTS.md
2. Read DESIGN.md
3. Read TESTS.md
4. Inspect existing implementation.
7. Do not assume missing functionality.
8. Do not modify unrelated files.

## Task Discipline

Implement exactly ONE task at a time.

Never implement future tasks proactively.

Never refactor unrelated code.

Never change architecture without explicit approval.

## Security

Never:

- hard-code credentials
- disable authentication
- bypass authorization
- bypass approval
- remove security tests
- introduce external model hosting
- introduce Hugging Face dependency

## UI Language & Localization
 
All user interfaces, frontend components, error messages, labels, buttons, tooltips, dialogs, alerts, and logs MUST be strictly 100% in English.

**SOLE EXCEPTION**:
The ONLY permitted non-English text in the frontend is the rendered date string when the user has selected Solar Hijri (Shamsi) calendar. All surrounding UI elements, menus, headers, settings, options, buttons, labels, and toggles must remain strictly 100% in English.

Never:
- use Persian (Farsi) or any non-English text in UI components, templates, alerts, forms, menus, or error states.
- translate UI strings or component labels into Persian, even if conversational replies to the user are in Persian.
- introduce Persian text into frontend menus, tabs, or settings forms.
- introduce RTL text into frontend code unless explicitly requested by the user.

## Testing

After implementation:

1. Run targeted tests.
2. Fix failures caused by your implementation.
3. Run regression tests.
4. Report exact results.

Never delete or weaken a failing test.

## Completion

A task can be marked DONE only when:

- implementation exists
- tests pass
- acceptance criteria pass
- documentation is updated
- no forbidden scope was introduced

## Stop Conditions

STOP and ask for human review if:

- architecture must change
- database schema requires destructive migration
- security model must change
- Source of Truth must change
- external dependency is required
- a task conflicts with REQUIREMENTS.md
- an acceptance criterion cannot be satisfied
