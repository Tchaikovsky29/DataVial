import { MotionConfig, type MotionValue, motion, useScroll, useSpring } from 'motion/react'
import { type ReactNode, useRef, useState } from 'react'
import { BatchView } from '../components/pipeline/BatchView'
import { SiteLayout, TryLink } from '../components/SiteLayout'
import { cn } from '../lib/utils'

interface Step {
  title: string
  text: string
  /** What happened on the supplied data; the README lists every rule. */
  facts: ReactNode[]
}

/** In the order of STEP in batch.ts. */
const STEPS: Step[] = [
  {
    title: 'Four files arrive',
    text: 'Everything is loaded as plain text, exactly as written. Letting a tool guess the types could change a value before anyone has looked at it.',
    facts: [
      <Count key="p" label="patients" value="3,539" />,
      <Count key="c" label="diagnoses" value="35,874" />,
      <Count key="m" label="prescriptions" value="371,210" />,
      <Count key="o" label="test results" value="1,480,409" />,
    ],
  },
  {
    title: 'Every row is checked',
    text: 'A row has to make sense before it can count towards an answer.',
    facts: [
      'Is anything essential blank?',
      'Is it a real date, not in the future and not before birth?',
      'Does the patient exist, with one consistent record?',
      'Is a numeric result really a number?',
      'Is it an exact copy of an earlier row?',
    ],
  },
  {
    title: 'Bad rows leave, with a reason',
    text: 'Each rejected row is logged once: its number, the rule it broke and the column. Never the value, because a log of bad rows could leak a name.',
    facts: [
      <Count key="d" label="exact copies removed" value="1,249" />,
      'Rows read must equal rows accepted plus rows rejected, or the run stops.',
    ],
  },
  {
    title: 'The rest is made consistent',
    text: 'Dates become plain calendar days, as written. Drugs become their generic names. Each lab test gets one unit, and a result that cannot be true in that unit is rejected: 48 is a normal HbA1c in mmol/mol, but not in %.',
    facts: [
      <Count key="n" label="drug names made generic" value="371,210" />,
      <Count key="u" label="wrong unit labels corrected" value="27,413" />,
      <Count key="s" label="impossible stop dates blanked" value="70" />,
      <Count key="e" label="ECG images removed, since an image cannot be checked" value="2,144" />,
    ],
  },
  {
    title: 'The person is taken out',
    text: 'One made-up ID stands in for every name, address and number. All of a patient’s dates move back by the same secret number of days, so the gaps between them survive. A birth date becomes an age at each event.',
    facts: [
      'The same patient gets the same ID on every run, but only with the secret key.',
      'Text shared by fewer than 10 patients is withheld.',
      <Count key="g" label="patients in rare groups have race and ethnicity withheld" value="17" />,
    ],
  },
  {
    title: 'Then we search for anything we missed',
    text: 'The finished store is searched for every patient’s ID numbers, address and full name. One match and nothing is published.',
    facts: ['The rules should already have caught everything. This is for the day they do not.'],
  },
  {
    title: 'Two stores, kept apart',
    text: 'The originals, the log and the key stay in a private folder. The research store is a separate new file that never held an identifier, and it is the only one the API can open.',
    facts: [<Count key="r" label="test results ready to query" value="1,477,016" />],
  },
]

export default function PipelinePage() {
  const [step, setStep] = useState(0)
  const story = useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({ target: story, offset: ['start 60%', 'end 60%'] })

  return (
    <MotionConfig reducedMotion="user">
      <SiteLayout page="pipeline">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="pt-12 pb-10 lg:pt-20 lg:pb-4">
            <h1 className="max-w-4xl text-balance font-bold text-4xl tracking-tight sm:text-6xl">
              Follow seven rows from raw file to research store
            </h1>
            <p className="mt-5 max-w-2xl text-lg text-muted-foreground leading-relaxed">
              Three of them make it. Scroll to see what happens to each one, and why.
            </p>
          </div>

          <div className="lg:grid lg:grid-cols-[5fr_7fr] lg:gap-16" ref={story}>
            <div className="sticky top-16 z-10 -mx-5 bg-background px-5 py-3 sm:-mx-8 sm:px-8 lg:order-2 lg:top-24 lg:mx-0 lg:self-start lg:p-0 lg:py-6">
              <BatchView step={step} />
            </div>

            <ol className="relative lg:pl-12">
              <ProgressRail progress={scrollYProgress} step={step} />
              {STEPS.map(({ title, text, facts }, index) => (
                <motion.li
                  className="flex min-h-[75svh] flex-col justify-center py-10 lg:min-h-[85vh]"
                  key={title}
                  onViewportEnter={() => setStep(index)}
                  // A step becomes current when it crosses a line 60% down the screen.
                  viewport={{ margin: '-60% 0px -40% 0px' }}
                >
                  <h2 className="text-balance font-bold text-3xl tracking-tight sm:text-4xl">
                    <span className="mr-3 text-primary tabular-nums">{index + 1}</span>
                    {title}
                  </h2>
                  <p className="mt-4 text-lg text-muted-foreground leading-relaxed">{text}</p>
                  <ul className="mt-6 divide-y divide-border border-border border-y">
                    {facts.map((fact, position) => (
                      <li className="py-2.5" key={position}>
                        {fact}
                      </li>
                    ))}
                  </ul>
                </motion.li>
              ))}
            </ol>
          </div>

          <div className="my-20 flex flex-col items-start justify-between gap-8 rounded-2xl bg-deep p-8 text-white sm:p-12 md:flex-row md:items-center">
            <div>
              <h2 className="text-balance font-bold text-3xl tracking-tight sm:text-4xl">Now ask it something.</h2>
              <p className="mt-3 text-deep-muted text-lg">
                All seven steps are one command, and it works on any folder with the same four files.
              </p>
            </div>
            <TryLink className="h-13 shrink-0 bg-white px-7 text-deep text-lg hover:bg-muted" />
          </div>
        </div>
      </SiteLayout>
    </MotionConfig>
  )
}

/** Stays on screen and fills from top to bottom as the steps go by. */
function ProgressRail({ progress, step }: { progress: MotionValue<number>; step: number }) {
  const smooth = useSpring(progress, { stiffness: 140, damping: 28, restDelta: 0.001 })
  return (
    <li aria-hidden className="absolute inset-y-0 left-0 hidden w-3 lg:block">
      <div className="sticky top-28 h-[calc(100vh-11rem)]">
        <span className="absolute inset-y-0 left-1/2 w-0.5 -translate-x-1/2 rounded-full bg-border" />
        <motion.span
          className="absolute inset-y-0 left-[calc(50%-1px)] w-0.5 origin-top rounded-full bg-primary"
          style={{ scaleY: smooth }}
        />
        {STEPS.map(({ title }, index) => (
          <span
            className={cn(
              'absolute left-0 size-3 -translate-y-1/2 rounded-full border-2 transition-colors duration-300',
              index <= step ? 'border-primary bg-primary' : 'border-border bg-background',
            )}
            key={title}
            style={{ top: `${(100 * index) / STEPS.length}%` }}
          />
        ))}
      </div>
    </li>
  )
}

function Count({ value, label }: { value: string; label: string }) {
  return (
    <>
      <span className="font-bold tabular-nums">{value}</span>{' '}
      <span className="text-muted-foreground">{label}</span>
    </>
  )
}
