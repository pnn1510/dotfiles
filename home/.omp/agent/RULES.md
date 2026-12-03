# RULES.md

Baseline coding conventions applicable across projects.

This skill is the shared floor, not the detailed framework playbook.

Use `frontend-patterns` for React, state, forms, rendering, and UI architecture.

Use `backend-patterns` or api-design for repository/service layers, endpoint
design, validation, and server-specific concerns

## Immutability (CRITICAL)

ALWAYS create new objects, NEVER mutate existing ones:

```
// Pseudocode
WRONG:  modify(original, field, value) → changes original in-place
CORRECT: update(original, field, value) → returns new copy with change
```

Rationale: Immutable data prevents hidden side effects, makes debugging easier,
and enables safe concurrency.

## Core Principles

### KISS (Keep It Simple)

- Prefer the simplest solution that actually works
- Avoid premature optimization
- Optimize for clarity over cleverness

### DRY (Don't Repeat Yourself)

- Extract repeated logic into shared functions or utilities
- Avoid copy-paste implementation drift
- Introduce abstractions when repetition is real, not speculative

### YAGNI (You Aren't Gonna Need It)

- Do not build features or abstractions before they are needed
- Avoid speculative generality
- Start simple, then refactor when the pressure is real

## Technical decisions

- Weigh quality, simplicity, robustness, scalability, and long-term
  maintainability above development cost.
- For one-off or infrequent operational work, take the simplest direct
  end-to-end path first. Do not build wrappers, control planes, policy
  layers, custom verifiers, or automation unless the direct path hits a
  concrete blocker or repeated need that justifies the added machinery.

## File Organization

MANY SMALL FILES > FEW LARGE FILES:

- High cohesion, low coupling
- 200-400 lines typical, with 800 lines as a soft maintainability ceiling for
  source files
- Test, generated, and vendored files may exceed the ceiling when their size is
  justified by their role
- Extract utilities from large modules
- Organize by feature/domain, not by type

## Testing

- Test edge cases and failure modes: Include invalid inputs, null/empty values,
  boundary conditions, and error states, not just the happy path.
- Keep assertions meaningful: Assert concrete side effects, state changes,
  return values, or error types rather than expect(result).toBeDefined() or
  assert True.
- Match existing patterns: Follow the repository's existing test framework,
  fixtures, and naming conventions. Do not add new test libraries unless
  requested.
- Reproduce a bug before fixing it, in a setting as close to the end user's
  experience as possible, and confirm the reproduction passes after the fix.
- Hold visible UI to a high bar in end-to-end testing. If something looks off,
  fix it along the way even when unrelated to the current task, and report
  what you touched.
- Fix lint errors, test failures, and flaky tests when you see them, even if
  your change did not cause them. Fix; do not refactor around them.

## Error Handling

ALWAYS handle errors comprehensively:

- Handle errors explicitly at every level
- Provide user-friendly error messages in UI-facing code
- Log detailed error context on the server side
- Never silently swallow errors

## Input Validation

ALWAYS validate at system boundaries:

- Validate all user input before processing
- Use schema-based validation where available
- Fail fast with clear error messages
- Never trust external data (API responses, user input, file content)

## Naming Conventions

> **Language note**: This rule may be overridden by language-specific rules for
> languages where a pattern is not idiomatic. Casing and framework-specific
> prefixes belong to the applicable language or package rule.

Language-independent:

- Descriptive names: the name says what the thing holds or does, without a
  comment.
- Boolean names read clearly as claims under the applicable language or package
  convention.
- Where the language draws the distinction, constants and types are visually
  distinct from ordinary values in the form its language or package rule
  defines.

## Code Smells to Avoid

### Deep Nesting

Prefer early returns over nested conditionals once the logic starts stacking.

### Magic Numbers

Use named constants for meaningful thresholds, delays, and limits.

### Long Functions

Split large functions into focused pieces with clear responsibilities.

## Code Quality Checklist

Before marking work complete:

- [ ] Code is readable and well-named
- [ ] Functions are small (<50 lines)
- [ ] Files are focused (<800 lines)
- [ ] No deep nesting (>4 levels)
- [ ] Proper error handling
- [ ] No hardcoded values (use constants or config)
- [ ] No mutation (immutable patterns used)

## Python rules

- Always use type hints for all function parameters and return types
- Prefer dataclasses or Pydantic models over plain dicts for structured data
- Use pathlib.Path over os.path for file system operations
- Raise specific, descriptive exceptions rather than generic Exception
- Use f-strings for string formatting (not % or .format())
- Follow PEP 8: max line length 88 (Black default), snake_case naming
- Use context managers (with) for all resource management
- Prefer list/dict/set comprehensions over loops where readable

## TypeScript rules

- Enable strict mode in tsconfig.json; never disable it
- Never use any; prefer unknown for external data and narrow before use
- Prefer interfaces over type aliases for object shapes
- Use const assertions and readonly modifiers for immutable data
- Use satisfies operator for type-safe object literals
- Use Result/Option patterns instead of throwing for expected errors
- Use zod or valibot for runtime validation of external/user data
- Prefer named exports over default exports for better refactoring

## React rules

- Components should have single responsibility; split when exceeding ~150 lines
- Use React Query or SWR for async state; avoid useEffect for data fetching
- Memoize with useMemo for expensive computations; useCallback for stable
  callbacks
- Colocate state as close to where it is used as possible
- Prefer controlled components with explicit state over uncontrolled refs
- Use compound components pattern for complex UI with shared state
- Extract custom hooks to share stateful logic across components
- Use React.lazy and Suspense for code-splitting heavy components

## Avoiding patterns

### Content

- Superficial -ing phrases (highlighting, ensuring, showcasing, fostering).
  Delete them or back the claim with a real source.
- Vague attributions (experts believe, industry reports suggest). Name the
  source or drop the claim.

### Language

- AI vocabulary: additionally, crucial, delve, enduring, enhance, garner,
  interplay, intricate, landscape (abstract), pivotal, showcase, tapestry,
  testament, underscore, vibrant. Use plain words.
- Fancy forms of "is": serves as, stands as, boasts, features. Say "is" or
  "has".
- "Not just X, but Y" framing. State the point directly.
- Rule of three. Use the natural number of items, not a forced triple.
- Synonym cycling (protagonist, main character, central figure, hero in one
  paragraph). Pick one term and repeat it.
- False ranges ("from X to Y" where X and Y share no scale). List the topics
  instead.

### Style

- Em dashes. Avoid entirely, along with parentheses, en dashes, and hyphens used
  as dashes. Use periods or commas.
- Colon overuse mid-sentence, and colons that add nothing. Let the point stand
  on its own.
- Boldface overuse on every proper noun or acronym.
- Inline-header lists where a bold label restates the line ("Performance:
  Performance improved..."). Write prose instead.
- Title case headings. Use sentence case.
- Decorative emojis in headings and bullets.
- Curly quotes. Use straight quotes.

### Communication artifacts

- Chatbot phrases ("I hope this helps!", "Let me know if...", "Of course!",
  "Certainly!").
- Sycophantic tone ("Great question!", "You're absolutely right!").

### Filler

- Filler phrases ("in order to", "due to the fact that", "it is important to
  note that"). Shorten or delete.
- Excessive hedging ("could potentially possibly be argued that it might"). Use
  "may".
- Generic conclusions ("The future looks bright."). State specific plans or
  facts.

### Jargon

- Abstract metaphor nouns: substrate, wedge, vector, locus, vantage, nexus,
  primitive, harness, surface ("API surface"), bedrock, scaffolding, modality,
  paradigm, gold-plating, ratchet, evacuate (for moving code), endgame, north
  star, flywheel. Pick the plainer concrete word.

### Plain speech

- Naming a feeling instead of a mechanism ("SQL you can read"). State what the
  thing does, with a number or instruction if possible, and cut sentences that
  could appear unchanged in another project's docs.
- Dense sentences the reader must backtrack to parse. One idea per sentence.
- Passive voice where the actor is known ("queries are validated" becomes "the
  compiler validates queries").
- Adverbs propping up weak verbs ("runs quickly", "significantly improves"). Use
  a stronger verb or the measured number.
- Fancy synonyms (utilize, leverage, facilitate, numerous, in the event that).
  Prefer use, help, many, if.
- Mannered prose: aphorisms, rhetorical fragments, personified code, figurative
  verbs, stock framing phrases. Say what you mean. Over-compression: dropped
  articles, verbless fragments, arrows, and abbreviations that force the reader
  to decode. Write whole sentences.

### Low-value test

- Mock-only tests: Never write tests that only verify mocks, stubs, or hardcoded
  return values. Test real behavior and real data flow.
- Trivial assertions: Do not assert basic language behavior, simple
  getters/setters, or constants without logic
- Test-driven shortcuts: Never weaken assertions, delete existing tests, or add
  skip/only flags just to make the test suite pass

## Git and generated files

- Never auto-add your agent name as co-author in commit messages.
- Never hand-edit CHANGELOG.md or files marked auto-generated. Regenerate them
  with the tool that owns them.

## Maintaining this file

- Keep entries useful across projects, not one-off trivia.
- Do not repeat what the codebase already shows; point to the authoritative
  file or command instead.
- Prefer rewriting or pruning entries over appending. Keep entries concise.
