import { FlaskConical, Pill, Stethoscope, X } from 'lucide-react'
import { type ReactNode, useId } from 'react'
import type { Catalogue, Criterion } from '../api'
import { criterionName, drugName, findEntry, unitName } from '../criteria'

const KINDS = {
  diagnosis: { icon: Stethoscope, name: 'Diagnosis' },
  drug: { icon: Pill, name: 'Drug' },
  lab: { icon: FlaskConical, name: 'Lab test' },
}

interface Props {
  criterion: Criterion
  catalogue: Catalogue
  /** Drugs in the query, which a lab test can be timed against. */
  drugs: string[]
  onChange: (criterion: Criterion) => void
  onRemove: () => void
}

export function CriterionRow({ criterion, catalogue, drugs, onChange, onRemove }: Props) {
  const { icon: Icon, name: kind } = KINDS[criterion.type]
  const name = criterionName(criterion, catalogue)

  return (
    <div className="flex gap-3 rounded-xl border border-border bg-surface p-4">
      <Icon aria-hidden className="mt-0.5 size-5 shrink-0 text-primary" />
      <div className="min-w-0 flex-1">
        <p className="font-semibold leading-snug">{name}</p>
        <p className="text-muted-foreground text-sm">{kind}</p>

        {criterion.type === 'drug' && (
          <Fields>
            <NumberField
              label="Minimum age at first prescription"
              max={90}
              min={0}
              onChange={(age) => onChange({ ...criterion, min_age_at_start: age })}
              step={1}
              value={criterion.min_age_at_start}
            />
          </Fields>
        )}

        {criterion.type === 'lab' && (
          <Fields>
            <NumberField
              label="Above"
              onChange={(above) => onChange({ ...criterion, above })}
              unit={unitName(findEntry(criterion, catalogue)?.unit)}
              value={criterion.above}
            />
            <NumberField
              label="Below"
              onChange={(below) => onChange({ ...criterion, below })}
              unit={unitName(findEntry(criterion, catalogue)?.unit)}
              value={criterion.below}
            />
            <TimingField
              drugs={drugs}
              onChange={(after_first) => onChange({ ...criterion, after_first })}
              value={criterion.after_first}
            />
          </Fields>
        )}
      </div>
      <button
        aria-label={`Remove ${name}`}
        className="-m-2 flex size-9 shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground"
        onClick={onRemove}
        type="button"
      >
        <X aria-hidden className="size-4" />
      </button>
    </div>
  )
}

function Fields({ children }: { children: ReactNode }) {
  return <div className="mt-3 flex flex-wrap gap-x-4 gap-y-3">{children}</div>
}

const FIELD = 'h-9 rounded-lg border border-field-border bg-surface px-2.5 text-sm tabular-nums'

interface NumberFieldProps {
  label: string
  value: number | undefined
  onChange: (value: number | undefined) => void
  unit?: string
  min?: number
  max?: number
  step?: number
}

function NumberField({ label, value, onChange, unit, min, max, step }: NumberFieldProps) {
  const id = useId()
  return (
    <div>
      <label className="mb-1 block text-muted-foreground text-sm" htmlFor={id}>
        {label}
      </label>
      <span className="flex items-center gap-1.5">
        <input
          className={`${FIELD} w-20`}
          id={id}
          max={max}
          min={min}
          onChange={(event) => {
            const number = event.target.valueAsNumber
            onChange(Number.isNaN(number) ? undefined : number)
          }}
          placeholder="Any"
          step={step ?? 'any'}
          type="number"
          value={value ?? ''}
        />
        {unit && <span className="text-muted-foreground text-sm">{unit}</span>}
      </span>
    </div>
  )
}

interface TimingFieldProps {
  drugs: string[]
  value: string | undefined
  onChange: (drug: string | undefined) => void
}

function TimingField({ drugs, value, onChange }: TimingFieldProps) {
  const id = useId()
  if (drugs.length === 0) return null
  return (
    <div>
      <label className="mb-1 block text-muted-foreground text-sm" htmlFor={id}>
        Taken
      </label>
      <select
        className={`${FIELD} pr-8`}
        id={id}
        onChange={(event) => onChange(event.target.value || undefined)}
        value={value ?? ''}
      >
        <option value="">at any time</option>
        {drugs.map((drug) => (
          <option key={drug} value={drug}>
            after starting {drugName(drug)}
          </option>
        ))}
      </select>
    </div>
  )
}
