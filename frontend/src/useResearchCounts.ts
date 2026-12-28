import { useEffect, useState } from 'react'
import { countSteps, loadTotal } from './api'
import { RESEARCH_QUESTION } from './criteria'

/** Everyone, then the patients left after each criterion. Null while loading. */
export type ResearchCounts = number[] | 'unavailable' | null

/** Asks the API the research question once, when the page opens. */
export function useResearchCounts(): ResearchCounts {
  const [counts, setCounts] = useState<ResearchCounts>(null)

  useEffect(() => {
    Promise.all([loadTotal(), countSteps(RESEARCH_QUESTION)]).then(
      ([total, answers]) => {
        const found = answers.flatMap((answer) => (answer.status === 'counted' ? [answer.patients] : []))
        const complete = total !== null && found.length === answers.length
        setCounts(complete ? [total, ...found] : 'unavailable')
      },
      () => setCounts('unavailable'),
    )
  }, [])

  return counts
}
