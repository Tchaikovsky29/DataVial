/** The invented patient and rows that the pipeline page follows. */

/** Steps of the page, in order. Later code compares against these. */
export const STEP = {
  load: 0,
  check: 1,
  reject: 2,
  clean: 3,
  protect: 4,
  search: 5,
  store: 6,
} as const

export interface Row {
  number: number
  patient: string
  date: string
  what: string
  value: string
  /** Why the row is rejected, and the step at which it leaves. */
  rejected?: { reason: string; at: number }
}

const PATIENT = '5b1d2c9e'
const VISIT = '2003-07-30T08:57:00Z'
const HBA1C = { patient: PATIENT, date: VISIT, what: 'HbA1c', value: '6.1 %' }

export const ROWS: Row[] = [
  {
    number: 1,
    patient: PATIENT,
    date: '2003-04-27T10:01:56Z',
    what: '24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet',
    value: '',
  },
  { number: 2, ...HBA1C },
  { number: 3, ...HBA1C, rejected: { reason: 'exact_duplicate', at: STEP.reject } },
  {
    number: 4,
    ...HBA1C,
    date: '2021-02-30T09:00:00Z',
    value: '7.2 %',
    rejected: { reason: 'invalid_date', at: STEP.reject },
  },
  {
    number: 5,
    ...HBA1C,
    patient: 'e07a41b3',
    value: '6.4 %',
    rejected: { reason: 'unknown_patient', at: STEP.reject },
  },
  { number: 6, ...HBA1C, value: '48 %', rejected: { reason: 'implausible_value', at: STEP.clean } },
  { number: 7, ...HBA1C, what: 'Globulin', value: '2.7 g/L' },
]

const SHIFTED: Record<string, string> = { '2003-04-27': '2002-11-14', '2003-07-30': '2003-02-16' }

/** How a row reads once the page has reached a step. */
export function rowAt(row: Row, step: number): Omit<Row, 'rejected' | 'number'> {
  let { patient, date, what, value } = row
  if (step >= STEP.clean) {
    date = date.slice(0, 10)
    if (what.includes('Metformin')) what = 'metformin'
    if (value === '2.7 g/L') value = '2.7 g/dL'
  }
  if (step >= STEP.protect) {
    patient = 'P-3f9ac07b'
    date = SHIFTED[date] ?? date
  }
  return { patient, date, what, value }
}

export const IDENTITY = [
  { field: 'Name', source: 'Maria Lopez', published: null },
  { field: 'Address', source: '12 Harbor Street', published: null },
  { field: 'SSN', source: '999-41-7730', published: null },
  { field: 'Born', source: '1957-04-07', published: 'Age 46' },
]
