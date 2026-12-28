/** Calls to the DataVial API. Every rule about what may be shown lives there. */

export type Criterion =
  | { type: 'diagnosis'; code: string }
  | { type: 'drug'; name: string; min_age_at_start?: number }
  | {
      type: 'lab'
      code: string
      above?: number
      below?: number
      after_first?: string
    }

export interface CodeEntry {
  code: string
  description: string
  unit: string | null
}

export type Answer =
  | { status: 'counted'; patients: number }
  | { status: 'refused' }
  | { status: 'invalid'; message: string }

export interface Catalogue {
  /** Everyone in the store, or null when that is too few to show. */
  total: number | null
  diagnoses: CodeEntry[]
  drugs: string[]
  labs: CodeEntry[]
}

export async function loadCatalogue(): Promise<Catalogue> {
  const [total, diagnoses, drugs, observations] = await Promise.all([
    loadTotal(),
    getJson<CodeEntry[]>('/codes/condition'),
    getJson<string[]>('/drugs'),
    getJson<CodeEntry[]>('/codes/observation'),
  ])
  // Results without a unit are text, which the API cannot compare to a limit.
  return { total, diagnoses, drugs, labs: observations.filter((test) => test.unit) }
}

export async function loadTotal(): Promise<number | null> {
  const response = await fetch('/total')
  if (response.status === 403) return null
  if (!response.ok) throw new Error(`The API answered ${response.status}`)
  return (await response.json()).patients
}

/** Counts after each criterion is added in turn. Each one is a separate, checked request. */
export function countSteps(criteria: object[]): Promise<Answer[]> {
  return Promise.all(criteria.map((_, index) => count(criteria.slice(0, index + 1))))
}

/** Takes any object, so the page can also show what a disallowed query gets. */
export async function count(criteria: object[]): Promise<Answer> {
  const response = await fetch('/count', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ criteria }),
  })
  if (response.status === 403) return { status: 'refused' }
  const body = await response.json()
  if (response.ok) return { status: 'counted', patients: body.patients }
  if (response.status === 422) {
    return { status: 'invalid', message: body.detail[0].msg.replace('Value error, ', '') }
  }
  throw new Error(`The API answered ${response.status}`)
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path)
  if (!response.ok) throw new Error(`The API answered ${response.status}`)
  return response.json()
}
