# Frontend

React 19, TypeScript, Vite and Tailwind 4 in `frontend/`. No component library, no state library, no router library. The backend serves the built files from `frontend/dist`, so there is one address and one process.

## Architecture

```text
main.tsx          takes the token from the start link
App.tsx           frame: menu, status bar, address -> page, command palette
  navigation.ts   top-level menu entries, in menu and screen-reader order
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

Addresses live after the `#`, so a page can be linked and the back button works. The sidebar groups those addresses as Work, Build, Assist and Control; the group labels are hidden when the menu is narrow. Escape closes the small-screen menu.

| Address | Page | File |
|---|---|---|
| `#/` | Command center | `CommandCenter.tsx` |
| `#/projects` | Projects | `Projects.tsx` |
| `#/projects/<id>/<tab>` | One project: overview, plan, research, design, build, simulation, testing, audit, documents, files, history. A software project shows the software lifecycle in place of the engineering parts, a hybrid one shows both | `ProjectWorkspace.tsx`, `Plan.tsx`, `Sdlc.tsx`, `Repositories.tsx` |
| `#/assistant` (old: `#/talk`) | Assistant | `Talk.tsx` |
| `#/components` | Real parts with proven numbers | `Components.tsx` |
| `#/agents` | Agents and workflow | `AgentCenter.tsx` |
| `#/workspace` | All results of all projects | `Workspace.tsx` |
| `#/workspace/<project>/<result>` | Engineering workspace: results and tasks on the left, the document, workflow, systems and files in the middle, facts and proof on the right, activity, tests, errors and history below | `Workspace.tsx` |
| `#/electronics/<tab>` | Electronics lab: simulate, results, compare, tools, choose a tool | `Electronics.tsx`, `components/electronics/` |
| `#/testing` | Simulation and tests of every active project, each labelled by its kind | `Testing.tsx` |
| `#/knowledge` | Documents, search, questions | `Knowledge.tsx` |
| `#/academic` | Academic papers list and create form | `Academic.tsx` |
| `#/academic/<id>` | One paper: details, chapters, references, preview and export | `Academic.tsx` |
| `#/safety` | Boards, physical approvals, bench tests, history | `SafetyCenter.tsx` |
| `#/settings` | Providers, models, voice, tools and their tests, backups, diagnostics | `Settings.tsx` |

The outer areas of the workspace close and resize, by pointer or arrow keys. The browser remembers their sizes. Below about 1090 px of page width they stack.

Ctrl+K (or the Jump to button in the header) opens the command palette. It jumps to pages, projects and active, failed or blocked tasks only. It lists no approvals, deletes, settings changes, releases or other high-impact actions; those stay in their own screens and gates. Arrow keys move the chosen option, Enter opens it, Escape closes without choosing, and closing returns focus to the button that opened the palette.

The project workspace shows a project breadcrumb and searches the loaded project's artifact titles, versions and saved content, including older versions. Escape clears the search. Tabs support arrow keys, Home and End. Search results open the existing artifact view and its review controls.

## Design tokens

All colors, fonts and shared classes are in `src/index.css`. Components use the names, never a hex value.

| Name | Use |
|---|---|
| `ink`, `side`, `panel`, `raised` | Background, from the page up to a chosen row |
| `line` | Borders |
| `text`, `dim` | Text, and less important text |
| `accent` | Links, the main button, work that runs |
| `violet` | The cool second color used in background accents |
| `teal` | Only: written by an AI model |
| `good`, `warn`, `bad` | Done, needs a look, failed. Always together with a word |
| `font-sans`, `font-mono` | Inter, and JetBrains Mono for identifiers, numbers and code. Both come with the app, nothing loads from the internet |
| `font-display` | Chakra Petch, for titles only. It comes with the app too |
| `ember` | The warm accent for the agent core. It never means a state |

Each page has its own accent. `App.tsx` writes the page's name on `<html data-page>`, and `index.css` sets `accent` from the `--hue-...` colors there. So use `accent` for links and highlights, and they follow the page. Good, warn and bad never change.

`Page art="..."` draws the page's picture from `components/PageArt.tsx`. `components/Family.tsx` holds the picture and the color of each agent: five kinds of work, one color each. A new agent needs a line in both of its lists. These pictures are decoration, so they show no data, and the text next to them says the same.

Classes: `btn`, `btn-main`, `btn-quiet`, `panel`, `link`, `label`, `code`. Motion follows the switch in the status bar. Until you use it, it follows the system's wish for less motion (`motion.ts`).

## Proof words

`components/Proof.tsx` shows how far a result got: generated, checked by rules or sources, compiled, simulated, tested on this computer, audited on paper, physically verified. It marks only the step that the result's own `state` reached. No state of the backend leads to "physically verified". A new state must be added there, or it shows as generated.

## 3D pictures

`components/hologram/` shows the circuit's parts and replays the simulation, with [Three.js](https://threejs.org) (MIT). It loads only when a page needs it.

- `stage.ts`: camera, turning, zoom, clicks, and freeing everything at the end. It draws only while something moves or changed.
- `parts.ts`: one symbol per kind of part. A new kind needs a model there, until then it is a box.
- `CircuitHologram.tsx`, `SimulationHologram.tsx`: the two pictures. Both show only what the data says, and give the same facts as text and form controls. Without WebGL the text and controls stay.
- `core.ts`, `CoreHologram.tsx`: the agent core on the command center. A dot is an agent, and it lights up only while that agent works.
- When motion is off, nothing moves until you press Play or turn motion on.

## Electronics lab

The schematic is drawn from the joints in the netlist, so it is not the original drawing. Choosing a part or a net marks its curves. The chart starts with the first three signals, which are the measured ones, and each unit has its own strip. A failed or refused run never has a curve. A result of a simulation is blue, never green: green is for what a person measured.

## API used

| Page | Routes under `/api` |
|---|---|
| Every page | `/work`, `/hardware/approvals`, `/models`, `/providers` |
| Command center | `/overview`, `/events`, `/projects` |
| Projects, project | `/projects`, `/projects/{id}`, its `/plan`, `/cancel`, `/tasks`, `/artifacts`, `/files`, `/file`, `/tasks/{id}/retry`, `/tasks/{id}/redo`, `/artifacts/{id}/decision`, `/events`, `/agents` |
| Software lifecycle | Under `/projects/{id}`: `/sdlc`, `/requirements`, `/repositories`, `/changes`, `/test-runs`, `/inspections`, `/releases` |
| Assistant | `/assistant`, `/assistant/conversations`, `/assistant/messages/{id}/confirm`, `/voice/status`, `/voice/transcribe`, `/voice/speak` |
| Knowledge | `/knowledge/documents`, `/knowledge/search`, `/knowledge/ask` |
| Academic | `/academic/papers`, `/academic/papers/{id}`, `/academic/papers/{id}/outline`, `/academic/papers/{id}/chapters`, `/academic/chapters/{id}`, `/academic/chapters/{id}/move`, `/academic/chapters/{id}/draft`, `/academic/papers/{id}/references`, `/academic/papers/{id}/references/from-project`, `/academic/references/{id}`, `/academic/papers/{id}/export` |
| Safety center | `/hardware/ports`, `/projects/{id}/hardware/approvals`, `/hardware/approvals/{id}/...`, `/artifacts/{id}/bench-results`, `/events` |
| Electronics | `/electronics/examples`, `/parse`, `/runs`, `/compare`, `/export`, `/tools`, `/recommend`, `/projects/{id}/pump-switch` |
| Agents | `/agents`, `/registry`, `/disciplines`, `/capabilities`, `/models` |
| Simulation and tests | `/projects/{id}/artifacts`, `/artifacts/{id}/bench-results` |
| Components | `/components`, `/components/shortlist` |
| Settings | `/settings`, `/overview`, `/providers`, `/providers/health`, `/models`, `/capabilities`, `/tool-checks`, `/tools/{id}/check`, `/backups`, `/voice/status` |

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

## Command center

The command center uses shared work data for task counts, project categories, progress and attention links. Project actions open the plan or the assistant with the selected project. Opening a different project from the command center starts a fresh conversation view and retains the message draft.

Provider status comes from recorded requests. Docker status describes executable discovery and does not establish that a container can run. Settings contains the separate tool and provider checks.

## Engineering assistant

The assistant offers project-specific draft questions for requirements, design evidence, testing and documentation. Selecting a question fills the message box. Sending remains a separate action. Idea exploration produces a suggested plan for review.

## Visual project workspace

Open a project’s workspace to switch between Chat, Build, Simulate, Code, PCB, Case and Files. Chat opens the assistant with the project selected. Build shows recorded interfaces and circuit connections, with an optional 3D circuit view. Simulate displays the latest recorded simulation and its limitations. Code and Case filter the existing project text-file browser. PCB reuses the existing board workflow for the selected project.

Case shows matching documentation, mechanical calculations and a parametric enclosure handoff for saved PCBs. The handoff displays a plan and isometric outline. Physical fit checks remain unavailable. The connection diagram represents recorded connections, not a manufacturing layout.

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
