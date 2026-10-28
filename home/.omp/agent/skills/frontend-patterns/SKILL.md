---
name: frontend-patterns
description: "React component architecture, state management, data fetching, forms, and rendering patterns. Use when building or reviewing React components, hooks, forms, async data fetching, or UI composition."
metadata:
  origin: ECC
---

# Frontend Development Patterns

React architecture and composition patterns for maintainable UIs.

## When to Activate

- Building or reviewing React components, hooks, or custom hooks
- Choosing where state lives, or how data flows between components
- Fetching async data (server state) in a component
- Building forms with validation
- Code-splitting a heavy route or widget
- A component has grown past ~150 lines or props are drilled >2 levels

## Core Principles

1. **Colocate state as low as possible.** State used by one branch of the tree
   lives in that branch. Lift only on real sharing.
2. **Server state ≠ client state.** Async data from APIs is cache state —
   own it with React Query/SWR, never `useEffect` + `useState`.
3. **Immutability always.** New objects/arrays on every update; never mutate.
4. **Composition over configuration.** Compound components share context
   instead of prop-drilling or boolean-prop explosion.

## Component Architecture

### Size and responsibility
- One responsibility per component; split at ~150 lines.
- Split by *why it changes*, not by visual region.
- Props in, events out; derive, don't duplicate.

### Compound components for complex shared-state UI

```tsx
// One provider, many slots — no prop drilling, no boolean explosion
const TabsContext = createContext<{
  active: string;
  setActive: (id: string) => void;
} | null>(null);

function Tabs({ defaultTab, children }: {
  defaultTab: string;
  children: React.ReactNode;
}) {
  const [active, setActive] = useState(defaultTab);
  const value = useMemo(() => ({ active, setActive }), [active]);
  return <TabsContext.Provider value={value}>{children}</TabsContext.Provider>;
}

function Tab({ id, children }: { id: string; children: React.ReactNode }) {
  const ctx = useTabsContext(); // throws if missing — fail fast
  const isActive = ctx.active === id;
  return (
    <button
      role="tab"
      aria-selected={isActive}
      onClick={() => ctx.setActive(id)}
    >
      {children}
    </button>
  );
}

function TabPanel({ id, children }: { id: string; children: React.ReactNode }) {
  const ctx = useTabsContext();
  if (ctx.active !== id) return null;
  return <div role="tabpanel">{children}</div>;
}

// Usage: consumer controls structure, provider owns state
<Tabs defaultTab="overview">
  <Tab id="overview">Overview</Tab>
  <Tab id="settings">Settings</Tab>
  <TabPanel id="overview">…</TabPanel>
  <TabPanel id="settings">…</TabPanel>
</Tabs>
```

## State Management

| Kind of state | Where it lives | Tool |
|---|---|---|
| Server data (API results) | Query cache | React Query / SWR |
| Form values + validation | Form library state | react-hook-form / conform + zod |
| Local UI (open/closed, hover) | Component | `useState` |
| Shared UI across a subtree | Nearest common parent | Context + `useMemo` value |
| URL-meaningful (filters, page) | URL | search params state |
| Session identity | App shell | Auth store / context |

**Never** put API responses in `useState` via `useEffect` — you lose caching,
dedup, retries, invalidation, and race protection.

```tsx
// FAIL: manual fetch races, no cache, refetch storms
const [data, setData] = useState(null);
useEffect(() => {
  fetch(`/api/markets?q=${q}`).then(r => r.json()).then(setData);
}, [q]);

// PASS: query owns caching, dedup, stale-while-revalidate, race safety
const { data, isLoading, error } = useQuery({
  queryKey: ["markets", q],
  queryFn: () => fetchMarkets(q),
});
```

### Immutable updates (CRITICAL)

```tsx
// PASS: new objects, new arrays
const updated = { ...user, name: "New" };
const added = [...items, newItem];
const renamed = items.map(i => i.id === id ? { ...i, name } : i);

// FAIL: mutation React can't see
user.name = "New";          // BAD
items.push(newItem);        // BAD
items[0].name = "New";      // BAD
```

## Data Fetching

- React Query / SWR for async state — caching, dedup, retries, and
  invalidation come free.
- Query keys are tuples: `["markets", filters]` — every input to the fetch
  belongs in the key.
- Mutations invalidate lists explicitly (`queryClient.invalidateQueries`).
- Memoize expensive derived values with `useMemo`; stabilize callbacks passed
  to memoized children with `useCallback`.

## Forms

- Schema-driven validation at the boundary; derive types from the schema:

```tsx
const schema = z.object({
  email: z.string().email(),
  quantity: z.number().int().min(1),
});
type OrderInput = z.infer<typeof schema>;
```

- Prefer uncontrolled inputs via a form library (react-hook-form) — fewer
  re-renders, validation at submit plus per-field on error.
- One error message per field, shown adjacent to the input, mapped from the
  schema result. Server errors map back onto fields the same way.
- Controlled components when you must transform or predict input;
  otherwise stay uncontrolled.

## Rendering

- Controlled components with explicit state over uncontrolled refs for
  anything the app logic reads.
- `React.lazy` + `Suspense` at route boundaries for heavy pages:

```tsx
const Settings = lazy(() => import("./routes/Settings"));

<Suspense fallback={<PageSkeleton />}>
  <Settings />
</Suspense>
```

- Keys are identity, not index: `key={item.id}`. Index keys corrupt state on
  reorder.
- Lists render `items.map(...)`; extract an `Item` component when the row
  exceeds a few lines.
- Early returns for guards; no `? :` chains nesting JSX deeper than ~3 levels.

## Custom Hooks

Extract a hook when *stateful* logic (state + effects + handlers) repeats
across components. The hook owns the state; components stay declarative.

```tsx
// Shared async-action hook: loading state + error state + race-safe set
function useDebouncedValue<T>(value: T, delayMs: number) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(t);   // cleanup prevents races
  }, [value, delayMs]);
  return debounced;
}
```

## Common Mistakes

| Mistake | Fix |
|---|---|
| `useEffect` + `useState` for API data | React Query / SWR |
| Prop drilling through >2 levels | Context or restructure ownership |
| Booleans stacking up (`isBig isFlat isDark`) | Compound components or variants map |
| Index as `key` in a reorderable list | Stable id key |
| Mutating state "just for this field" | Spread to a new object |
| One 400-line component file | Split by responsibility; hook out logic |
| Memoizing everything defensively | Memoize measured hot paths + stable identities |

**Remember**: Components render what state says, not what they can reach into.
If a component reaches out (ref reads, global writes), move that state down or
up to where it belongs.
