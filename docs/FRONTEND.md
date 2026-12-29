# Frontend

React 19, TypeScript, Vite and Tailwind 4 in `frontend/`. No component library, no state library, no router library. The backend serves the built files from `frontend/dist`, so there is one address and one process.

## Architecture

```text
main.tsx          takes the token from the start link
App.tsx           frame: menu, status bar, address -> page
  ui.tsx          shared parts: Page, Panel, Tabs, Badge, Confirm, Problem, Loading, Empty, messages
  work.tsx        one shared picture of what runs now, kept fresh for every page
  api.ts          call(), useLoad() and the types of the backend's answers
  pages/          one file per page, and the views of each kind of result
  components/     parts used by more than one page, or too big for one
```

- **The backend decides.** The screens show state and send requests. They never check approvals themselves, and no page keeps a copy of a rule. An approve button sends the same request the API would refuse if anything changed.
- **One poll.** `WorkProvider` asks `/api/work` and `/api/hardware/approvals` every 3 seconds while tasks run and every 20 seconds otherwise, and not at all while the window is hidden. Pages read it with `useWork()` and do not poll the same facts. After an action, call `reload()`.
- **Everything else** loads with `useLoad(path)`, which gives `data`, `error` and `reload`.
- **Only real data.** If the backend does not know something, the page says so or leaves it out. Progress is "7 of 12 tasks done", never a guess.

## Navigation

Addresses live after the `#`, so a page can be linked and the back button works.

| Address | Page | File |
|---|---|---|
| `#/` | Command center | `CommandCenter.tsx` |
| `#/projects` | Projects | `Projects.tsx` |
| `#/projects/<id>/<tab>` | One project: overview, plan, research, design, build, simulation, testing, audit, documents, files, history | `ProjectWorkspace.tsx`, `Plan.tsx` |
| `#/assistant` (old: `#/talk`) | Assistant | `Talk.tsx` |
| `#/agents` | Agents and workflow | `AgentCenter.tsx` |
| `#/workspace/<project>/<result>` | Engineering workspace: one result in full | `Workspace.tsx` |
| `#/knowledge` | Documents, search, questions | `Knowledge.tsx` |
| `#/safety` | Boards, physical approvals, bench tests, history | `SafetyCenter.tsx` |
| `#/settings` | Providers, models, voice, backups, diagnostics | `Settings.tsx` |

## Design tokens

All colors, fonts and shared classes are in `src/index.css`. Components use the names, never a hex value.

| Name | Use |
|---|---|
| `ink`, `side`, `panel`, `raised` | Background, from the page up to a chosen row |
| `line` | Borders |
| `text`, `dim` | Text, and less important text |
| `accent` | Links, the main button, work that runs |
| `teal` | Only: written by an AI model |
| `good`, `warn`, `bad` | Done, needs a look, failed. Always together with a word |
| `font-sans`, `font-mono` | Inter, and JetBrains Mono for identifiers, numbers and code. Both come with the app, nothing loads from the internet |

Classes: `btn`, `btn-main`, `btn-quiet`, `panel`, `link`, `label`, `code`. Motion stops when the system asks for reduced motion.

## Proof words

`components/Proof.tsx` shows how far a result got: generated, checked by rules or sources, compiled, simulated, tested on this computer, audited on paper, physically verified. It marks only the step that the result's own `state` reached. No state of the backend leads to "physically verified". A new state must be added there, or it shows as generated.

## 3D pictures

`components/hologram/` shows the circuit's parts and replays the simulation, with [Three.js](https://threejs.org) (MIT). It loads only when a page needs it.

- `stage.ts`: camera, turning, zoom, clicks, and freeing everything at the end. It draws only while something moves or changed.
- `parts.ts`: one symbol per kind of part. A new kind needs a model there, until then it is a box.
- `CircuitHologram.tsx`, `SimulationHologram.tsx`: the two pictures. Both show only what the data says, and give the same facts as text and form controls. Without WebGL the text and controls stay.
- When the system asks for less motion, nothing moves until you press Play.

## API used

| Page | Routes under `/api` |
|---|---|
| Every page | `/work`, `/hardware/approvals`, `/models`, `/providers` |
| Command center | `/overview`, `/events`, `/projects` |
| Projects, project | `/projects`, `/projects/{id}`, its `/plan`, `/cancel`, `/tasks`, `/artifacts`, `/files`, `/file`, `/tasks/{id}/retry`, `/artifacts/{id}/decision`, `/events`, `/agents` |
| Assistant | `/assistant`, `/assistant/conversations`, `/assistant/messages/{id}/confirm`, `/voice/status`, `/voice/transcribe`, `/voice/speak` |
| Knowledge | `/knowledge/documents`, `/knowledge/search`, `/knowledge/ask` |
| Safety center | `/hardware/ports`, `/projects/{id}/hardware/approvals`, `/hardware/approvals/{id}/...`, `/artifacts/{id}/bench-results`, `/events` |
| Settings | `/settings`, `/overview`, `/providers`, `/models`, `/capabilities`, `/backups`, `/voice/status` |

Every request carries the access token. A key that was saved is never sent back to the page.

## Run it

Build once and let the backend serve it:

```powershell
npm run build
```

Work on the screens with instant reload, from `frontend`, while Dagsmith runs on port 8765:

```powershell
npm run dev
```

To use another backend, set `DAGSMITH_API`, for example `http://127.0.0.1:8766`. The page at the new address needs the token once: open it with `#token=<your token>` at the end.

Check before a commit:

```powershell
npm test
```

```powershell
npm run typecheck
```

## Add a page

1. Make `src/pages/MyPage.tsx`. Start with `<Page title="...">` and put the content in `<Panel title="...">`.
2. Read shared state with `useWork()`, other data with `useLoad()`. Show `Loading`, `Empty` and `Problem` with a retry.
3. Add the address to `Content` in `App.tsx`, and a line in `NAV` if it belongs in the menu.
4. Add a test next to it. `pages/command.test.tsx` shows how the backend is replaced in tests.

## Add a component

1. Look in `ui.tsx` and `components/` first.
2. Used by one page: keep it in that page. Used by two: put it in `components/`, or in `ui.tsx` if it knows nothing about engineering.
3. A new kind of result needs a view in `pages/`, a line in `Results.tsx`, a place in `Plan.tsx` (`PLACE`) and its type in `api.ts`. Until then the page shows its raw content and says so.

Rules for both: a real button or link for every action, a label on every input, a word next to every color, wide tables in their own scroll box. Text from boards, documents and models is never rendered as HTML. An approve or start button is never inside a form, so Enter cannot press it.
