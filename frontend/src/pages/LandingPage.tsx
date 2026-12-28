import { ArrowRight, Minus } from 'lucide-react'
import { type ReactNode, useLayoutEffect } from 'react'
import { LiveAnswer } from '../components/LiveAnswer'
import { PeopleScene, SCENE_HEIGHT } from '../components/PeopleScene'
import { SiteLayout, TryLink } from '../components/SiteLayout'
import { useResearchCounts } from '../useResearchCounts'

/** Figures below are for the supplied dataset; the README lists every rule and count. */
const STAGES = [
  {
    name: 'Load',
    text: 'Four files, 1.9 million rows. Every row is accepted or logged with the reason it was not. Nothing disappears silently.',
    before: 'A row repeated exactly',
    after: 'Removed and logged',
  },
  {
    name: 'Clean',
    text: 'One date format, generic drug names and one unit per lab test. Wrong labels are corrected, not blindly converted.',
    before: '24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet',
    after: 'metformin',
  },
  {
    name: 'Protect',
    text: 'A new store is written without names, addresses or ID numbers, then searched for any that slipped through.',
    before: 'Name, address, SSN',
    after: 'P-3f9ac07be2',
  },
  {
    name: 'Answer',
    text: 'Researchers ask through an API that only returns counts, and refuses the ones that would point at someone.',
    before: 'Who takes this rare drug?',
    after: 'Count withheld',
  },
]

const RECORD = [
  { field: 'Name', source: 'Maria Lopez', store: null },
  { field: 'Address', source: '12 Harbor Street, Quincy', store: null },
  { field: 'SSN', source: '999-41-7730', store: null },
  { field: 'Patient ID', source: '5b1d2c9e-77a0-…', store: 'P-3f9ac07be2' },
  { field: 'Born', source: '7 April 1957', store: 'Age 46 at this visit' },
  { field: 'Started metformin', source: '27 April 2003', store: '14 November 2002' },
  { field: 'First HbA1c after', source: '30 July 2003', store: '16 February 2003' },
]

export default function LandingPage() {
  const counts = useResearchCounts()
  const sceneMissing = counts === 'unavailable'

  // The browser looks for the #section before this page has drawn it, so go
  // there now, and again if the scene above it turns out not to be shown.
  useLayoutEffect(() => {
    const section = document.getElementById(window.location.hash.slice(1))
    section?.scrollIntoView({ behavior: 'instant' })
  }, [sceneMissing])

  return (
    <SiteLayout page="home">
      <Section className="grid items-center gap-12 py-14 lg:grid-cols-[6fr_5fr] lg:gap-16 lg:py-24">
        <div>
          <h1 className="text-balance font-bold text-5xl leading-[1.03] tracking-tight sm:text-7xl">
            Ask how many, never who.
          </h1>
          <p className="mt-6 max-w-xl text-muted-foreground text-xl leading-relaxed">
            DataVial turns raw patient records into one clean, private dataset. Researchers can
            count patients by diagnosis, drug and lab value without ever seeing a record.
          </p>
          <div className="mt-9 flex flex-wrap items-center gap-x-7 gap-y-4">
            <TryLink className="h-13 px-7 text-lg" />
            <a className="font-semibold text-primary underline underline-offset-4 hover:text-primary-strong" href="/pipeline/">
              See how it works
            </a>
          </div>
        </div>
        <LiveAnswer counts={counts} />
      </Section>

      {Array.isArray(counts) && <PeopleScene counts={counts} />}
      {/* Holds the scene's place while it loads, so nothing below it jumps. */}
      {counts === null && <div className={`bg-deep ${SCENE_HEIGHT}`} />}

      <div className="border-border border-y bg-surface">
        <Section className="py-20 lg:py-24" id="how-it-works">
          <Heading title="From raw files to a safe answer">
            Real records are messy: repeated rows, wrong units, dates that cannot be true. One
            command runs all four stages.
          </Heading>
          <ol className="mt-12 divide-y divide-border border-border border-y">
            {STAGES.map(({ name, text, before, after }, index) => (
              <li className="grid gap-x-10 gap-y-4 py-8 lg:grid-cols-[12rem_1fr_1fr] lg:items-center" key={name}>
                <h3 className="font-bold text-3xl tracking-tight">
                  <span className="mr-3 text-primary tabular-nums">{index + 1}</span>
                  {name}
                </h3>
                <p className="max-w-prose text-lg text-muted-foreground">{text}</p>
                <p className="flex flex-wrap items-center gap-3 rounded-xl bg-muted px-4 py-3">
                  <span className="text-muted-foreground">{before}</span>
                  <ArrowRight aria-label="becomes" className="size-4 shrink-0 text-primary" />
                  <span className="font-semibold">{after}</span>
                </p>
              </li>
            ))}
          </ol>
          <a
            className="mt-10 inline-block font-semibold text-lg text-primary underline underline-offset-4 hover:text-primary-strong"
            href="/pipeline/"
          >
            Follow one patient’s rows through all of it
          </a>
        </Section>
      </div>

      <div className="bg-deep text-white">
        <Section className="grid gap-12 py-20 lg:grid-cols-[4fr_6fr] lg:gap-16 lg:py-24" id="privacy">
          <div>
            <h2 className="text-balance font-bold text-4xl tracking-tight sm:text-5xl">
              What a researcher’s copy leaves behind
            </h2>
            <p className="mt-5 text-deep-muted text-lg leading-relaxed">
              Every date for one patient moves by the same secret number of days. The real dates are
              gone, but the 94 days between these two events are not.
            </p>
            <p className="mt-4 text-deep-muted text-lg leading-relaxed">
              Made-up IDs and date shifts come from a secret key that never leaves the private side.
            </p>
          </div>
          <div>
            <table className="w-full text-left text-sm sm:text-base">
              <caption className="mb-4 text-left text-deep-muted text-sm">
                An invented patient, before and after
              </caption>
              <thead>
                <tr className="border-white/25 border-b text-sm">
                  <th className="py-3 pr-4 font-semibold">Detail</th>
                  <th className="py-3 pr-4 font-semibold">Source file</th>
                  <th className="py-3 font-semibold">Research store</th>
                </tr>
              </thead>
              <tbody>
                {RECORD.map(({ field, source, store }) => (
                  <tr className="border-white/12 border-b" key={field}>
                    <th className="py-3.5 pr-4 font-normal text-deep-muted">{field}</th>
                    <td className="py-3.5 pr-4">{source}</td>
                    <td className="py-3.5 font-semibold">
                      {store ?? (
                        <span className="flex items-center gap-2 font-normal text-deep-muted">
                          <Minus aria-hidden className="size-4" />
                          Left out
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      </div>

      <Section className="py-20 lg:py-24">
        <Heading title="Two harmless counts can expose one person">
          Refusing small counts is not enough. DataVial also checks what a count gives away when it
          is compared with a broader one, or with an answer you already have.
        </Heading>
        <div className="mt-12 grid items-stretch gap-4 text-center md:grid-cols-[1fr_auto_1fr_auto_1fr] md:gap-6">
          <Sum label="take a drug" value="215" />
          <Sign>−</Sign>
          <Sum label="take it and have a diagnosis" value="214" />
          <Sign>=</Sign>
          <Sum highlighted label="person, now identifiable" value="1" />
        </div>
        <p className="mt-8 max-w-2xl text-lg text-muted-foreground">
          In this example both counts are well over 10. DataVial answers the first and withholds the
          second, so the subtraction never happens.
        </p>
      </Section>

      <Section className="pb-24">
        <div className="flex flex-col items-start justify-between gap-8 rounded-2xl bg-muted p-8 sm:p-12 md:flex-row md:items-center">
          <div>
            <h2 className="text-balance font-bold text-3xl tracking-tight sm:text-4xl">
              Ask your own question, or try to break it.
            </h2>
            <p className="mt-3 text-lg text-muted-foreground">
              The query page has four ready-made attempts to single someone out.
            </p>
          </div>
          <TryLink className="h-13 shrink-0 px-7 text-lg" />
        </div>
      </Section>
    </SiteLayout>
  )
}

function Section({ id, className = '', children }: { id?: string; className?: string; children: ReactNode }) {
  return (
    <section className={`mx-auto max-w-7xl px-5 sm:px-8 ${className}`} id={id}>
      {children}
    </section>
  )
}

function Heading({ title, children }: { title: string; children: ReactNode }) {
  return (
    <>
      <h2 className="max-w-3xl text-balance font-bold text-4xl tracking-tight sm:text-5xl">{title}</h2>
      <p className="mt-5 max-w-2xl text-lg text-muted-foreground leading-relaxed">{children}</p>
    </>
  )
}

function Sum({ value, label, highlighted = false }: { value: string; label: string; highlighted?: boolean }) {
  return (
    <div className={`rounded-2xl border p-8 ${highlighted ? 'border-deep bg-deep text-white' : 'border-border bg-surface'}`}>
      <p className="font-bold text-7xl tracking-tight tabular-nums">{value}</p>
      <p className={`mt-2 ${highlighted ? 'text-deep-muted' : 'text-muted-foreground'}`}>{label}</p>
    </div>
  )
}

function Sign({ children }: { children: ReactNode }) {
  return <p className="self-center font-bold text-4xl text-primary">{children}</p>
}
