import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { countSteps, loadTotal } from '../api'
import { RESEARCH_QUESTION } from '../criteria'
import { CountUp } from './CountUp'

const LABELS = ['Everyone', 'With type 2 diabetes', 'Started metformin as adults', 'HbA1c above 5.7% afterwards']

/** The research question, asked of the API when the page opens. */
export function LiveAnswer() {
  const [counts, setCounts] = useState<number[] | null>(null)
  const [unavailable, setUnavailable] = useState(false)

  useEffect(() => {
    Promise.all([loadTotal(), countSteps(RESEARCH_QUESTION)]).then(
      ([total, answers]) => {
        const found = answers.flatMap((answer) => (answer.status === 'counted' ? [answer.patients] : []))
        if (total !== null && found.length === answers.length) setCounts([total, ...found])
        else setUnavailable(true)
      },
      () => setUnavailable(true),
    )
  }, [])

  return (
    <div className="rounded-2xl bg-deep p-7 text-white sm:p-9">
      <p className="font-medium text-lg leading-snug">
        How many adults with type 2 diabetes had an HbA1c above 5.7% after starting metformin?
      </p>
      {unavailable ? (
        <p className="mt-8 text-deep-muted">This dataset cannot answer that without describing too few people.</p>
      ) : (
        <>
          <p className="mt-6 min-h-[1em] font-bold text-8xl leading-none tracking-tight tabular-nums sm:text-9xl">
            {counts && <CountUp to={counts[counts.length - 1]} />}
          </p>
          <ol className="mt-8 min-h-48 space-y-4">
            {counts?.map((value, index) => (
              <li key={LABELS[index]}>
                <div className="flex justify-between gap-4 text-sm">
                  <span className="text-deep-muted">{LABELS[index]}</span>
                  <span className="font-semibold tabular-nums">{value.toLocaleString('en')}</span>
                </div>
                <div className="mt-1.5 h-2 rounded-r bg-white/10">
                  <motion.div
                    animate={{ width: `${(100 * value) / counts[0]}%` }}
                    className="h-full rounded-r bg-[#6fc7bf]"
                    initial={{ width: 0 }}
                    transition={{ duration: 0.8, delay: index * 0.12, ease: [0.16, 1, 0.3, 1] }}
                  />
                </div>
              </li>
            ))}
          </ol>
        </>
      )}
      <p className="mt-6 text-deep-muted text-sm">Answered by the API as this page opened.</p>
    </div>
  )
}
