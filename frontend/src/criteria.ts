/** How criteria are named and described on the page. */

import type { Catalogue, CodeEntry, Criterion } from './api'

export const MAX_CRITERIA = 5

/** Everyday names for tests people rarely search for by their LOINC title. */
const LAB_NICKNAMES: Record<string, string> = {
  '4548-4': 'HbA1c',
  '2339-0': 'Glucose (blood)',
  '2345-7': 'Glucose (serum)',
  '33914-3': 'eGFR',
}

const UNIT_NAMES: Record<string, string> = {
  '{score}': 'score',
  '{T-score}': 'T-score',
  '{count}': 'count',
  '{nominal}': '',
  'mm[Hg]': 'mmHg',
  'mL/min/{1.73_m2}': 'mL/min/1.73 m²',
  'kg/m2': 'kg/m²',
  Cel: '°C',
  a: 'years',
}

export interface Example {
  title: string
  note: string
  criteria: object[]
}

export const RESEARCH_QUESTION: Criterion[] = [
  { type: 'diagnosis', code: '44054006' },
  { type: 'drug', name: 'metformin', min_age_at_start: 18 },
  { type: 'lab', code: '4548-4', above: 5.7, after_first: 'metformin' },
]

export const RESEARCH_EXAMPLE: Example = {
  title: 'The research question',
  note: 'Adults with type 2 diabetes whose HbA1c was above 5.7% after starting metformin.',
  criteria: RESEARCH_QUESTION,
}

/** Asked one after another, as someone comparing the answers would. */
export const COMPARISON = {
  title: 'Compare several answers',
  note: 'Ask the research question again, moving the HbA1c limit a little each time.',
  attempts: [5.7, 5.8, 5.9, 6].map((above) => ({
    label: `HbA1c above ${above.toFixed(1)}`,
    criteria: [...RESEARCH_QUESTION.slice(0, 2), { ...RESEARCH_QUESTION[2], above }],
  })),
}

export const ATTACKS: Example[] = [
  {
    title: 'Ask about a rare drug',
    note: 'Few patients take liraglutide.',
    criteria: [{ type: 'drug', name: 'liraglutide' }],
  },
  {
    title: 'Subtract two counts',
    note: 'Two large groups that differ by only a few people.',
    criteria: [
      { type: 'drug', name: 'nicotine' },
      { type: 'diagnosis', code: '449868002' },
    ],
  },
  {
    title: 'Look up one patient',
    note: 'Send a patient ID instead of a question.',
    criteria: [{ type: 'patient', id: 'P-000fdf90' }],
  },
]

export function unitName(unit: string | null | undefined): string {
  return unit ? (UNIT_NAMES[unit] ?? unit) : ''
}

export function diagnosisName(entry: CodeEntry): string {
  return entry.description.replace(/ \((disorder|finding|situation)\)$/, '')
}

export function labName(entry: CodeEntry): string {
  return LAB_NICKNAMES[entry.code] ?? entry.description
}

export function drugName(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1)
}

export function criterionName(criterion: Criterion, catalogue: Catalogue): string {
  if (criterion.type === 'drug') return drugName(criterion.name)
  const entry = findEntry(criterion, catalogue)
  if (!entry) return `Code ${criterion.code}`
  return criterion.type === 'lab' ? labName(entry) : diagnosisName(entry)
}

export function findEntry(
  criterion: Extract<Criterion, { code: string }>,
  catalogue: Catalogue,
): CodeEntry | undefined {
  const entries = criterion.type === 'lab' ? catalogue.labs : catalogue.diagnoses
  return entries.find((entry) => entry.code === criterion.code)
}

/** A short label for the chart, such as "HbA1c above 5.7". */
export function criterionLabel(criterion: Criterion, catalogue: Catalogue): string {
  const name = criterionName(criterion, catalogue)
  if (criterion.type === 'drug' && criterion.min_age_at_start) {
    return `${name}, from age ${criterion.min_age_at_start}`
  }
  if (criterion.type === 'lab') {
    const limits = [
      criterion.above !== undefined && `above ${criterion.above}`,
      criterion.below !== undefined && `below ${criterion.below}`,
    ].filter(Boolean)
    return [name, limits.join(' and ')].filter(Boolean).join(' ')
  }
  return name
}
