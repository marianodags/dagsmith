import { useState } from 'react'
import { call, type Project } from '../api'
import { LIFECYCLES, SOFTWARE_TYPES } from '../lifecycle'
import { Field, Problem, useAction } from '../ui'
import { useWork } from '../work'

/** Creates a project and opens it. Used by the command center and the project list. */
export function NewProjectForm() {
  const { reload } = useWork()
  const { busy, error, submit } = useAction()
  const [lifecycle, setLifecycle] = useState('engineering')
  const [projectType, setProjectType] = useState('')
  const create = submit(async (form) => {
    const disciplines = form.lifecycle_type === 'hybrid'
      ? form.disciplines.split(',').map((d) => d.trim()).filter(Boolean)
      : []
    const p = await call<Project>('/projects', 'POST', {
      name: form.name,
      description: form.description,
      lifecycle_type: form.lifecycle_type,
      project_type: form.lifecycle_type === 'engineering' ? null : form.project_type,
      disciplines,
    })
    void reload()
    location.hash = `#/projects/${p.id}`
  })
  const hint = LIFECYCLES.find((x) => x.value === lifecycle)?.hint
  return (
    <form onSubmit={create} className="space-y-3">
      <div className="grid items-start gap-3 lg:grid-cols-[18rem_minmax(0,1fr)]">
        <Field label="Project name"><input name="name" required maxLength={120} placeholder="Gesture robotic arm" /></Field>
        <Field label="What do you want to build?">
          <textarea name="description" rows={2} maxLength={20000} placeholder="A small ESP32 robotic arm that follows my hand movements" /></Field>
      </div>
      <div className="grid items-start gap-3 md:grid-cols-2">
        <Field label="Kind of work" hint={hint}>
          <select name="lifecycle_type" value={lifecycle} onChange={(e) => { setLifecycle(e.target.value); setProjectType('') }}>
            {LIFECYCLES.map((x) => <option key={x.value} value={x.value}>{x.label}</option>)}
          </select>
        </Field>
        {lifecycle !== 'engineering' && (
          <Field label="Software project type">
            <select name="project_type" required value={projectType} onChange={(e) => setProjectType(e.target.value)}>
              <option value="">Choose a type</option>
              {SOFTWARE_TYPES.map((x) => <option key={x.value} value={x.value}>{x.label}</option>)}
            </select>
          </Field>
        )}
      </div>
      {lifecycle === 'hybrid' && (
        <Field label="Engineering disciplines" hint="Separate with commas. A hybrid project needs at least one.">
          <input name="disciplines" required maxLength={500} placeholder="Electronics, Firmware" />
        </Field>
      )}
      <Problem>{error}</Problem>
      <button className="btn-main" disabled={busy}>{busy ? 'Creating…' : 'Create project'}</button>
    </form>
  )
}
