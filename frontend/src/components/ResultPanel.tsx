import { CircleSlash, FlaskConical, Pill, ShieldCheck, Stethoscope } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import type { ReactNode } from 'react'
import type { Answer, Catalogue } from '../api'
import { cn } from '../lib/utils'
import { FunnelChart } from './charts/funnel-chart'
import { CountUp } from './CountUp'
import { Spoiler } from './kokonutui/spoiler-text'

/** The answer after adding each criterion in turn. The last is the result. */
export interface Step {
  label: string
  answer: Answer
}

export type Result =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'failed' }
  | { status: 'answered'; id: number; steps: Step[] }
  /** Separate questions, asked one after another. */
  | { status: 'compared'; id: number; steps: Step[] }

interface Props {
  result: Result
  catalogue: Catalogue
}

export function ResultPanel({ result, catalogue }: Props) {
  const refused =
    result.status === 'answered' && result.steps[result.steps.length - 1].answer.status === 'refused'

  return (
    <section
      aria-label="Result"
      aria-live="polite"
      className={cn(
        'flex flex-col rounded-2xl border border-border bg-surface p-6 transition-colors duration-300 sm:p-9 lg:min-h-[36rem]',
        refused && 'border-deep bg-deep text-white',
      )}
    >
      <AnimatePresence initial={false} mode="wait">
        <motion.div
          animate={{ opacity: 1, y: 0 }}
          className="flex flex-1 flex-col"
          exit={{ opacity: 0 }}
          initial={{ opacity: 0, y: 8 }}
          key={'id' in result ? result.id : result.status}
          transition={{ duration: 0.18 }}
        >
          <ResultBody catalogue={catalogue} result={result} />
        </motion.div>
      </AnimatePresence>
    </section>
  )
}

function ResultBody({ result, catalogue }: Props) {
  if (result.status === 'loading') return <Message title="Counting…" />
  if (result.status === 'failed') {
    return (
      <Message title="The API did not answer">
        Check that <code>python -m src.api</code> is still running, then count again.
      </Message>
    )
  }
  if (result.status === 'idle') return <Everyone catalogue={catalogue} />

  if (result.status === 'compared') return <Compared steps={result.steps} />

  const { total } = catalogue
  // The narrowing starts from everyone, so the first criterion shows its own cut.
  const steps = total === null ? result.steps : [everyoneStep(total), ...result.steps]
  const { answer } = steps[steps.length - 1]
  if (answer.status === 'counted') {
    return <Counted criteria={result.steps.length} patients={answer.patients} steps={steps} />
  }
  if (answer.status === 'refused') return <Refused steps={steps} />
  return <Invalid message={answer.message} />
}

function everyoneStep(total: number): Step {
  return { label: 'Everyone', answer: { status: 'counted', patients: total } }
}

function Everyone({ catalogue }: { catalogue: Catalogue }) {
  const choices = [
    { icon: Stethoscope, name: 'diagnoses', count: catalogue.diagnoses.length },
    { icon: Pill, name: 'drugs', count: catalogue.drugs.length },
    { icon: FlaskConical, name: 'lab tests', count: new Set(catalogue.labs.map((lab) => lab.code)).size },
  ]
  if (catalogue.total === null) return <Message title="Your count will appear here" />
  return (
    <>
      <BigNumber value={catalogue.total} />
      <p className="mt-3 text-lg text-muted-foreground">patients in the research store</p>
      <div className="mt-auto pt-10">
        <h3 className="font-semibold">Narrow them down by</h3>
        <ul className="mt-4 grid gap-6 border-border border-t pt-6 sm:grid-cols-3">
          {choices.map(({ icon: Icon, name, count }) => (
            <li key={name}>
              <Icon aria-hidden className="size-6 text-primary" />
              <p className="mt-3 font-bold text-4xl tabular-nums tracking-tight">{count}</p>
              <p className="text-muted-foreground">{name}</p>
            </li>
          ))}
        </ul>
        <p className="mt-8 text-muted-foreground">
          Codes and drugs found in fewer than 10 patients are not offered.
        </p>
      </div>
    </>
  )
}

function Counted({ patients, criteria, steps }: { patients: number; criteria: number; steps: Step[] }) {
  const stages = steps.flatMap(({ label, answer }) =>
    answer.status === 'counted' ? [{ label, value: answer.patients }] : [],
  )
  const hidden = steps.length - stages.length
  return (
    <>
      <BigNumber value={patients} />
      <p className="mt-3 text-lg text-muted-foreground">
        {criteria === 1 ? 'patients match' : `patients match all ${criteria} criteria`}
      </p>
      {stages.length > 1 && (
        <div className="mt-auto pt-10">
          <h3 className="mb-4 font-semibold">How the group narrows</h3>
          <div className="hidden sm:block">
            <Funnel stages={stages} />
          </div>
          <StepList className="sm:hidden" steps={steps} />
          {hidden > 0 && (
            <p className="mt-3 text-muted-foreground text-sm">
              {hidden === 1 ? 'One step is' : `${hidden} steps are`} not shown, to protect a small
              group.
            </p>
          )}
        </div>
      )}
    </>
  )
}

const percent = new Intl.NumberFormat('en', { maximumSignificantDigits: 2 })

/** Labels sit above the shape, because the chart's own cover its thin end. */
function Funnel({ stages }: { stages: { label: string; value: number }[] }) {
  return (
    <>
      <div
        className="mb-5 grid gap-1"
        style={{ gridTemplateColumns: `repeat(${stages.length}, minmax(0, 1fr))` }}
      >
        {stages.map(({ label, value }, index) => (
          <div className="border-border border-l pl-3" key={label}>
            <p className="font-bold text-2xl tabular-nums">{value.toLocaleString('en')}</p>
            <p className="font-medium text-sm leading-snug">{label}</p>
            <p className="mt-0.5 text-muted-foreground text-sm">
              {index === 0 ? 'in the store' : `${percent.format((100 * value) / stages[0].value)}% of everyone`}
            </p>
          </div>
        ))}
      </div>
      <FunnelChart
        data={stages}
        layers={3}
        showLabels={false}
        showPercentage={false}
        showValues={false}
      />
    </>
  )
}

function Refused({ steps }: { steps: Step[] }) {
  return (
    <>
      <h3 className="flex items-center gap-2 font-semibold text-lg">
        <ShieldCheck aria-hidden className="size-5 text-deep-muted" />
        Count withheld
      </h3>
      <p className="mt-6 font-bold text-5xl tracking-tight sm:text-6xl">
        <Spoiler label="Hidden area. Activate to see what is behind it.">Nothing was sent</Spoiler>
      </p>
      <p className="mt-6 max-w-xl text-deep-muted text-lg">
        The API sends no number, so there is none in this page to uncover.
      </p>

      <StepList className="mt-8" steps={steps} />

      <div className="mt-auto pt-8">
        <p className="font-semibold">Why a count is withheld</p>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-deep-muted">
          <li>It is under 10 patients, or</li>
          <li>comparing it with a broader count, or an earlier answer, would describe under 10 patients.</li>
        </ul>
        <p className="mt-3 text-deep-muted">
          We do not say which, because that is a clue too. Removing a criterion or widening a limit
          may help.
        </p>
      </div>
    </>
  )
}

function Compared({ steps }: { steps: Step[] }) {
  const withheld = steps.filter(({ answer }) => answer.status === 'refused').length
  return (
    <>
      <h3 className="flex items-center gap-2 font-semibold text-lg">
        <ShieldCheck aria-hidden className="size-5 text-primary" />
        The API remembers what it has told you
      </h3>
      <p className="mt-6 text-balance font-bold text-4xl tracking-tight sm:text-5xl">
        {withheld} of {steps.length} answers withheld
      </p>
      <ol className="mt-8 divide-y divide-border border-border border-y">
        {steps.map(({ label, answer }) => (
          <li className="flex items-baseline justify-between gap-4 py-3.5 text-lg" key={label}>
            <span>{label}</span>
            {answer.status === 'counted' ? (
              <span className="font-bold text-2xl tabular-nums">{answer.patients.toLocaleString('en')}</span>
            ) : (
              <span className="rounded-lg bg-deep px-3 py-1 font-semibold text-base text-white">Withheld</span>
            )}
          </li>
        ))}
      </ol>
      <p className="mt-auto max-w-2xl pt-8 text-lg text-muted-foreground">
        Each question is harmless alone. But subtracting two close answers would count the few people
        in between, so the API withholds any answer whose patients differ from an earlier one’s by
        fewer than 10.
      </p>
    </>
  )
}

function Invalid({ message }: { message: string }) {
  return (
    <div className="m-auto max-w-lg text-center">
      <CircleSlash aria-hidden className="mx-auto size-10 text-primary" />
      <h3 className="mt-4 font-bold text-2xl">Not a question the API accepts</h3>
      <p className="mt-2 text-lg text-muted-foreground">
        It only counts patients by diagnosis, drug or lab value. Nothing was looked up.
      </p>
      <p className="mt-6 rounded-xl bg-muted p-4 text-left text-sm">
        <span className="font-semibold">API message: </span>
        {message}
      </p>
    </div>
  )
}

function BigNumber({ value }: { value: number }) {
  return (
    <p className="font-bold text-8xl leading-none tracking-tight tabular-nums sm:text-9xl">
      <CountUp to={value} />
    </p>
  )
}

function StepList({ steps, className = '' }: { steps: Step[]; className?: string }) {
  return (
    <ol className={`divide-y divide-current/15 border-current/15 border-y ${className}`}>
      {steps.map(({ label, answer }, index) => (
        <li className="flex justify-between gap-4 py-2.5" key={label}>
          <span>
            {index > 1 && 'and '}
            {label}
          </span>
          <span className="font-semibold tabular-nums">
            {answer.status === 'counted' ? answer.patients.toLocaleString('en') : 'Withheld'}
          </span>
        </li>
      ))}
    </ol>
  )
}

function Message({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="m-auto max-w-sm text-center">
      <p className="font-semibold text-lg">{title}</p>
      {children && <p className="mt-2 text-muted-foreground">{children}</p>}
    </div>
  )
}
