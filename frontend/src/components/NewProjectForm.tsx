import { call, type Project } from '../api'
import { Field, Problem, useAction } from '../ui'
import { useWork } from '../work'

/** Creates a project and opens it. Used by the command center and the project list. */
export function NewProjectForm() {
  const { reload } = useWork()
  const { busy, error, submit } = useAction()
  const create = submit(async (form) => {
    const p = await call<Project>('/projects', 'POST', { name: form.name, description: form.description })
    void reload()
    location.hash = `#/projects/${p.id}`
  })
  return (
    <form onSubmit={create} className="space-y-3">
      <div className="grid items-start gap-3 lg:grid-cols-[18rem_minmax(0,1fr)]">
        <Field label="Project name"><input name="name" required maxLength={120} placeholder="Gesture robotic arm" /></Field>
        <Field label="What do you want to build?">
          <textarea name="description" rows={2} maxLength={20000} placeholder="A small ESP32 robotic arm that follows my hand movements" /></Field>
      </div>
      <Problem>{error}</Problem>
      <button className="btn-main" disabled={busy}>{busy ? 'Creating…' : 'Create project'}</button>
    </form>
  )
}
