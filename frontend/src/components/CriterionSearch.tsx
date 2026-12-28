import { FlaskConical, Pill, Stethoscope } from 'lucide-react'
import { useMemo } from 'react'
import type { Catalogue, Criterion } from '../api'
import { diagnosisName, drugName, labName, unitName } from '../criteria'
import ActionSearchBar, { type CommandItem } from './kokonutui/action-search-bar'

interface Props {
  catalogue: Catalogue
  onAdd: (criterion: Criterion) => void
}

/** One search box over every diagnosis, drug and lab test that can be queried. */
export function CriterionSearch({ catalogue, onAdd }: Props) {
  const items = useMemo(() => toItems(catalogue), [catalogue])

  function add(item: CommandItem) {
    const [type, value] = splitOnce(item.id)
    if (type === 'drug') onAdd({ type, name: value })
    if (type === 'diagnosis' || type === 'lab') onAdd({ type, code: value })
  }

  return (
    <ActionSearchBar
      className="z-20 max-w-none [&_input]:outline-none [&_input]:placeholder:text-muted-foreground [&>div]:focus-within:outline-2 [&>div]:focus-within:outline-primary"
      defaultRecent={[]}
      items={items}
      label="Add a diagnosis, drug or lab test"
      onSelect={(item) => add(item)}
      placeholder="Add a diagnosis, drug or lab test"
      shortcut
    />
  )
}

function toItems({ diagnoses, drugs, labs }: Catalogue): CommandItem[] {
  return [
    {
      id: 'diagnoses',
      label: 'Diagnoses',
      icon: <Stethoscope className="size-4" />,
      placeholder: 'Search diagnoses',
      children: diagnoses.map((entry) => ({
        id: `diagnosis:${entry.code}`,
        label: diagnosisName(entry),
        keywords: [entry.code],
      })),
    },
    {
      id: 'drugs',
      label: 'Drugs',
      icon: <Pill className="size-4" />,
      placeholder: 'Search drugs',
      children: drugs.map((name) => ({ id: `drug:${name}`, label: drugName(name) })),
    },
    {
      id: 'labs',
      label: 'Lab tests',
      icon: <FlaskConical className="size-4" />,
      placeholder: 'Search lab tests',
      children: uniqueByCode(labs).map((entry) => ({
        id: `lab:${entry.code}`,
        label: [labName(entry), unitName(entry.unit)].filter(Boolean).join(' · '),
        keywords: [entry.code, entry.description],
      })),
    },
  ]
}

/** Some codes have two descriptions; the first is enough to pick from. */
function uniqueByCode<T extends { code: string }>(entries: T[]): T[] {
  return [...new Map([...entries].reverse().map((entry) => [entry.code, entry])).values()].reverse()
}

function splitOnce(id: string): [string, string] {
  const at = id.indexOf(':')
  return [id.slice(0, at), id.slice(at + 1)]
}
