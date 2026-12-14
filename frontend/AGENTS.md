# frontend/AGENTS.md

Read the [root instructions](../AGENTS.md) first. These rules apply to `frontend/`.

## Stack and commands

- Use Node 24, Yarn Classic (v1), React 19 with React Compiler, strict TypeScript 5.9 and Vite 8.
- From `frontend/`, run `nvm use`, `yarn install` and `yarn dev`. Add dependencies with `yarn add`
  or `yarn add -D` and commit `yarn.lock`. Do not use npm or pnpm.
- Ask before adding a UI framework, router, state manager or CSS library. Change Vite, TypeScript,
  ESLint or Prettier configs only for tooling tasks.

## UI and Tailwind CSS 4

- Reuse `@/components/ui` and Tabler icons. Merge classes with `cn()` and define variants with
  `cva()` as in [Button.tsx](src/components/ui/Button.tsx).
- Use Tailwind colors or existing theme tokens (`primary`, `secondary`, `foreground`, `action`).
  Define new colors in `@theme` in [index.css](src/index.css). Never hardcode hex colors in JSX.
- Prefer standard utilities like `text-xs` over pixel values. Avoid fixed heights for variable content.
  Check narrow screens and long product or file names. Use `min-w-0` with `truncate` in flex layouts
  or `wrap-anywhere` when users need the full text.
- Write UI text in Russian. Use semantic elements, input labels, accessible names for icon buttons
  and descriptive `alt` text for product photos.

## Components and types

- Keep one function component per `PascalCase.tsx` file. Declare a named `ComponentNameProps` type.
  Use `camelCase.ts` for helpers and hooks. Use `@/` across modules and relative imports within one.
- Split large pages into components. Keep page or step components in the nearest `components/`
  folder. Move option lists, status maps and step definitions into a nearby `constants.ts`.
- Reuse domain types from `@/types` and `Nullable<T>` from `@/types/common`. Keep GTIN and other
  codes as strings to preserve leading zeros. Use `import type` for type-only imports.
- Narrow `unknown` instead of using `any`. Do not use `@ts-ignore`. Use non-null assertions only
  when provably safe. Add `memo`, `useMemo` or `useCallback` only for a measured need.

## Forms and data

- Use React Hook Form for all forms. Share one `FormProvider` across steps and read values with
  `useFormContext`. Preserve values when steps unmount. Use `Controller` for controlled inputs.
- Use Wouter for navigation. Pass data already available after saving via navigation state when
  possible. Handle direct visits without that state. Avoid redundant requests.
- Route HTTP calls through the shared Axios `apiClient` in `src/api/`. Follow
  [products](src/api/products/) with `<resource>.api.ts`, `types.ts` and `index.ts`.
  Match [docs/api.md](../docs/api.md) and handle loading, empty results and errors.
- Read `VITE_API_BASE_URL` from the root `.env`. Keep secrets out of `VITE_*` variables.

## Before pushing

Run `yarn ts:check && yarn lint && yarn format:check && yarn build` from `frontend/`.
