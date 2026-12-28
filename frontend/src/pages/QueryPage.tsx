import { ArrowRight } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { type Catalogue, type Criterion, count, countSteps, loadCatalogue } from '../api'
import { CriterionRow } from '../components/CriterionRow'
import { CriterionSearch } from '../components/CriterionSearch'
import { RequestJson } from '../components/RequestJson'
import { type Result, ResultPanel } from '../components/ResultPanel'
import { SiteLayout } from '../components/SiteLayout'
import {
  ATTACKS,
  COMPARISON,
  criterionLabel,
  type Example,
  MAX_CRITERIA,
  RESEARCH_EXAMPLE,
  RESEARCH_QUESTION,
} from '../criteria'

interface Item {
  id: number
  criterion: Criterion
}

export default function QueryPage() {
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [items, setItems] = useState<Item[]>([])
  const [result, setResult] = useState<Result>({ status: 'idle' })
  // Set when an example sends something the builder cannot express.
  const [rawRequest, setRawRequest] = useState<object[] | null>(null)
  const nextId = useRef(1)
  const latestRun = useRef(0)
  const resultArea = useRef<HTMLDivElement>(null)

  useEffect(() => {
    loadCatalogue().then(setCatalogue, () => setLoadFailed(true))
  }, [])

  const criteria = items.map((item) => item.criterion)
  const drugs = drugsIn(criteria)

  function edit(next: Item[]) {
    // A lab test cannot be timed against a drug that has been removed.
    const remaining = drugsIn(next.map((item) => item.criterion))
    setItems(
      next.map((item) =>
        item.criterion.type === 'lab' && !remaining.includes(item.criterion.after_first ?? '')
          ? { ...item, criterion: { ...item.criterion, after_first: undefined } }
          : item,
      ),
    )
    latestRun.current++
    setRawRequest(null)
    setResult({ status: 'idle' })
  }

  function withIds(list: Criterion[]): Item[] {
    return list.map((criterion) => ({ id: nextId.current++, criterion }))
  }

  /** Counts after each criterion is added, so the page can show the narrowing. */
  function run(request: object[], labels: string[]) {
    return show(async (id) => {
      const answers = await countSteps(request)
      const steps = answers.map((answer, index) => ({ label: labels[index], answer }))
      return { status: 'answered', id, steps }
    })
  }

  function compareAnswers() {
    edit(withIds(RESEARCH_QUESTION))
    show(async (id) => {
      const steps = []
      // One at a time, because each answer decides what the next may give away.
      for (const { label, criteria } of COMPARISON.attempts) {
        steps.push({ label, answer: await count(criteria) })
      }
      return { status: 'compared', id, steps }
    })
  }

  async function show(ask: (id: number) => Promise<Result>) {
    const id = ++latestRun.current
    setResult({ status: 'loading' })
    // The button may be far from the result, above all on a phone.
    resultArea.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    try {
      const next = await ask(id)
      if (id === latestRun.current) setResult(next)
    } catch {
      if (id === latestRun.current) setResult({ status: 'failed' })
    }
  }

  function runCriteria(list: Criterion[], from: Catalogue) {
    run(list, list.map((criterion) => criterionLabel(criterion, from)))
  }

  function showExample(example: object[], from: Catalogue) {
    if (example.every(isCriterion)) {
      edit(withIds(example))
      runCriteria(example, from)
    } else {
      edit([])
      setRawRequest(example)
      run(example, example.map(() => ''))
    }
  }

  return (
    <SiteLayout page="try">
      <div className="mx-auto max-w-7xl px-5 pt-10 pb-20 sm:px-8 lg:pt-14">
      <h1 className="font-bold text-4xl tracking-tight">Ask a question</h1>
      <p className="mt-2 mb-8 max-w-2xl text-lg text-muted-foreground">
        Add criteria to narrow the patients down, then count who is left.
      </p>

      {loadFailed && (
        <p className="rounded-xl border border-field-border bg-surface p-5" role="alert">
          Cannot reach the API. Start it with <code>python -m src.api</code>, then reload this page.
        </p>
      )}

      {catalogue && (
        <div className="grid items-start gap-8 lg:grid-cols-[5fr_8fr] lg:gap-10">
          <div>
            <h2 className="mb-3 font-semibold text-xl">Patients who match</h2>
            {items.length < MAX_CRITERIA ? (
              <CriterionSearch
                catalogue={catalogue}
                onAdd={(criterion) => edit([...items, ...withIds([criterion])])}
              />
            ) : (
              <p className="py-3 text-muted-foreground text-sm">
                That is the most a query can have. Remove one to add another.
              </p>
            )}

            <ul className="mt-3">
              <AnimatePresence initial={false}>
                {items.map((item) => (
                  <motion.li
                    animate={{ opacity: 1, height: 'auto' }}
                    className="overflow-hidden"
                    exit={{ opacity: 0, height: 0 }}
                    initial={{ opacity: 0, height: 0 }}
                    key={item.id}
                    transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
                  >
                    <div className="pb-3">
                      <CriterionRow
                        catalogue={catalogue}
                        criterion={item.criterion}
                        drugs={drugs}
                        onChange={(criterion) =>
                          edit(items.map((other) => (other.id === item.id ? { ...other, criterion } : other)))
                        }
                        onRemove={() => edit(items.filter((other) => other.id !== item.id))}
                      />
                    </div>
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>

            <button
              className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-primary font-semibold text-white transition-colors hover:bg-primary-strong disabled:bg-muted disabled:text-muted-foreground"
              disabled={items.length === 0 || result.status === 'loading'}
              onClick={() => runCriteria(criteria, catalogue)}
              type="button"
            >
              Count patients
              <ArrowRight aria-hidden className="size-4" />
            </button>

            <Examples
              onCompare={compareAnswers}
              onPick={({ criteria }) => showExample(criteria, catalogue)}
            />
          </div>

          <div className="min-w-0 scroll-my-24" ref={resultArea}>
            <ResultPanel catalogue={catalogue} result={result} />
            {(rawRequest || items.length > 0) && <RequestJson criteria={rawRequest ?? criteria} />}
          </div>
        </div>
      )}
      </div>
    </SiteLayout>
  )
}

interface ExamplesProps {
  onPick: (example: Example) => void
  onCompare: () => void
}

function Examples({ onPick, onCompare }: ExamplesProps) {
  return (
    <div className="mt-10">
      <h2 className="font-semibold text-xl">Or start from an example</h2>
      <ExampleList examples={[RESEARCH_EXAMPLE]} onPick={onPick} />
      <h3 className="mt-6 font-semibold">Try to single someone out</h3>
      <ExampleList examples={[COMPARISON]} onPick={onCompare} />
      <ExampleList examples={ATTACKS} onPick={onPick} />
    </div>
  )
}

interface ExampleListProps<T> {
  examples: T[]
  onPick: (example: T) => void
}

function ExampleList<T extends { title: string; note: string }>({ examples, onPick }: ExampleListProps<T>) {
  return (
    <ul className="mt-3 divide-y divide-border overflow-hidden rounded-xl border border-border bg-surface">
      {examples.map((example) => (
        <li key={example.title}>
          <button
            className="group flex w-full items-center justify-between gap-4 px-4 py-3 text-left -outline-offset-2 transition-colors hover:bg-muted"
            onClick={() => onPick(example)}
            type="button"
          >
            <span>
              <span className="block font-medium">{example.title}</span>
              <span className="block text-muted-foreground text-sm">{example.note}</span>
            </span>
            <ArrowRight
              aria-hidden
              className="size-4 shrink-0 text-primary transition-transform group-hover:translate-x-1"
            />
          </button>
        </li>
      ))}
    </ul>
  )
}

function drugsIn(criteria: Criterion[]): string[] {
  return [...new Set(criteria.flatMap((c) => (c.type === 'drug' ? [c.name] : [])))]
}

function isCriterion(value: object): value is Criterion {
  return 'type' in value && ['diagnosis', 'drug', 'lab'].includes(String(value.type))
}
