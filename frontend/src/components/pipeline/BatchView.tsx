import { Database, KeyRound, ListX, LockKeyhole, Search, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import type { ReactNode } from 'react'
import { cn } from '../../lib/utils'
import { IDENTITY, ROWS, type Row, rowAt, STEP } from './batch'

const STATUS = [
  'As written in the files',
  'Checking every row',
  'Rejected rows leave',
  'Made consistent',
  'Identity removed',
  'Searching for anything left',
  'Stored',
]

const EASE = [0.16, 1, 0.3, 1] as const

/** The pinned picture: the same rows, shown as they are at the current step. */
export function BatchView({ step }: { step: number }) {
  return (
    <div
      aria-hidden
      className="flex flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-[0_20px_50px_-30px_rgb(10_54_56/0.45)] lg:h-[34rem]"
    >
      <div className="flex items-center justify-between border-border border-b px-4 py-2.5 text-sm sm:px-6 sm:py-3.5">
        <Swap className="font-semibold" value={STATUS[step]} />
        <span className="text-muted-foreground">Invented patient</span>
      </div>
      <AnimatePresence initial={false} mode="wait">
        {step === STEP.store ? (
          <Fade key="stores">
            <Stores />
          </Fade>
        ) : (
          <Fade key="batch">
            <Batch step={step} />
          </Fade>
        )}
      </AnimatePresence>
    </div>
  )
}

function Fade({ children }: { children: ReactNode }) {
  return (
    <motion.div
      animate={{ opacity: 1 }}
      className="flex min-h-0 flex-1 flex-col"
      exit={{ opacity: 0 }}
      initial={{ opacity: 0 }}
      transition={{ duration: 0.2 }}
    >
      {children}
    </motion.div>
  )
}

function Batch({ step }: { step: number }) {
  const rows = ROWS.filter((row) => !hasLeft(row, step))
  const log = ROWS.filter((row) => hasLeft(row, step))
  const searching = step === STEP.check || step === STEP.search

  return (
    <>
      <dl className="grid grid-cols-4 gap-3 bg-muted px-4 py-2.5 text-xs sm:px-6 sm:py-4 sm:text-sm">
        {IDENTITY.map(({ field, source, published }) => (
          <div className="min-w-0" key={field}>
            <dt className="text-muted-foreground">{field}</dt>
            <dd className="truncate font-medium">
              {step < STEP.protect ? (
                <Swap value={source} />
              ) : (
                <Swap
                  className={published ? 'text-primary' : 'font-normal text-muted-foreground'}
                  value={published ?? 'Left out'}
                />
              )}
            </dd>
          </div>
        ))}
      </dl>

      <div className="relative">
        {searching && (
          <motion.div
            animate={{ top: '100%' }}
            className="pointer-events-none absolute inset-x-0 z-10 h-0.5 bg-primary shadow-[0_0_18px_3px_var(--glow)]"
            initial={{ top: '0%' }}
            key={step}
            transition={{ duration: 1.6, ease: 'easeInOut', repeat: Number.POSITIVE_INFINITY, repeatType: 'reverse' }}
          />
        )}
        <ul className="text-xs sm:text-sm">
          <AnimatePresence initial={false} mode="popLayout">
            {rows.map((row) => (
              <motion.li
                animate={{ opacity: 1, x: 0 }}
                className="border-border border-b"
                exit={{ opacity: 0, x: 80 }}
                initial={{ opacity: 0, x: 80 }}
                key={row.number}
                layout="position"
                transition={{ duration: 0.45, ease: EASE }}
              >
                <RowLine row={row} step={step} />
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      </div>

      <div className="mt-auto border-border border-t bg-muted px-4 py-2.5 text-xs sm:px-6 sm:py-4 sm:text-sm">
        {step === STEP.search ? (
          <p className="flex items-center gap-2 font-semibold">
            <Search className="size-4 text-primary" />
            ID numbers, addresses and full names found: 0
          </p>
        ) : (
          <>
            <p className="flex items-center gap-2 font-semibold">
              <ListX className="size-4 text-reject" />
              Rejection log
              <span className="font-normal text-muted-foreground tabular-nums">
                {log.length === 0 ? 'empty' : `${log.length} rows`}
              </span>
            </p>
            <ul className="mt-2 hidden flex-wrap gap-2 sm:flex">
              <AnimatePresence initial={false}>
                {log.map(({ number, rejected }) => (
                  <motion.li
                    animate={{ opacity: 1, y: 0 }}
                    className="rounded-lg bg-surface px-2.5 py-1"
                    exit={{ opacity: 0 }}
                    initial={{ opacity: 0, y: -24 }}
                    key={number}
                    transition={{ duration: 0.4, delay: 0.15, ease: EASE }}
                  >
                    <span className="text-muted-foreground">Row {number}</span> {rejected?.reason}
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          </>
        )}
      </div>
    </>
  )
}

function RowLine({ row, step }: { row: Row; step: number }) {
  const { patient, date, what, value } = rowAt(row, step)
  // A row is flagged one step before it leaves.
  const flagged = row.rejected !== undefined && step >= STEP.check && step === row.rejected.at - 1
  return (
    <div
      className={cn(
        'grid grid-cols-[1.25rem_5.5rem_1fr_4rem] items-center gap-2 px-4 py-1.5 transition-colors duration-500 sm:grid-cols-[1.25rem_5.5rem_10.5rem_1fr_4rem] sm:gap-3 sm:px-6 sm:py-2.5',
        flagged && 'bg-reject-surface',
      )}
    >
      <span className="text-muted-foreground tabular-nums">
        {step >= STEP.protect ? '' : flagged ? <X className="size-4 text-reject" /> : row.number}
      </span>
      <Swap className="hidden truncate sm:block" value={patient} />
      <Swap className="truncate tabular-nums" value={date} />
      {flagged ? (
        <span className="truncate font-semibold text-reject">{row.rejected?.reason}</span>
      ) : (
        <Swap className="truncate" value={what} />
      )}
      <Swap className="text-right font-medium tabular-nums" value={value} />
    </div>
  )
}

function Stores() {
  return (
    <div className="grid flex-1 gap-2 p-3 sm:gap-5 sm:p-6 lg:grid-rows-2">
      <div className="rounded-xl bg-muted p-3 sm:p-6">
        <p className="flex items-center gap-2 font-bold sm:text-xl">
          <LockKeyhole className="size-5 text-primary" />
          Private folder
        </p>
        <ul className="mt-2 text-muted-foreground text-xs sm:mt-3 sm:space-y-2 sm:text-base">
          <li className="flex items-center gap-2">
            <Database className="size-4" /> Original rows
          </li>
          <li className="flex items-center gap-2">
            <ListX className="size-4" /> Rejection log and counts of every change
          </li>
          <li className="flex items-center gap-2">
            <KeyRound className="size-4" /> Secret key for IDs and date shifts
          </li>
        </ul>
      </div>
      <motion.div
        animate={{ opacity: 1, y: 0 }}
        className="rounded-xl bg-deep p-3 text-white sm:p-6"
        initial={{ opacity: 0, y: 24 }}
        transition={{ duration: 0.5, delay: 0.15, ease: EASE }}
      >
        <p className="flex items-center gap-2 font-bold sm:text-xl">
          <Database className="size-5 text-glow" />
          Research store
        </p>
        <ul className="mt-2 text-xs sm:mt-3 sm:space-y-2 sm:text-base">
          {ROWS.filter((row) => !row.rejected).map((row) => {
            const { patient, date, what, value } = rowAt(row, STEP.store)
            return (
              <li className="grid grid-cols-[5rem_5rem_1fr_auto] whitespace-nowrap sm:grid-cols-[6rem_6rem_1fr_auto] gap-2 text-deep-muted tabular-nums" key={row.number}>
                <span>{patient}</span>
                <span>{date}</span>
                <span className="text-white">{what}</span>
                <span className="text-white">{value}</span>
              </li>
            )
          })}
        </ul>
      </motion.div>
    </div>
  )
}

function hasLeft(row: Row, step: number): boolean {
  return row.rejected !== undefined && step >= row.rejected.at
}

/** Text that cross-fades when it changes, with a brief highlight. */
function Swap({ value, className }: { value: string; className?: string }) {
  return (
    <span className={cn('block', className)}>
      <AnimatePresence initial={false} mode="wait">
        <motion.span
          animate={{ opacity: 1, y: 0, backgroundColor: 'rgb(111 199 191 / 0)' }}
          className="rounded"
          exit={{ opacity: 0, y: -6, transition: { duration: 0.12 } }}
          initial={{ opacity: 0, y: 6, backgroundColor: 'rgb(111 199 191 / 0.55)' }}
          key={value}
          transition={{ duration: 0.25, backgroundColor: { duration: 1.4 } }}
        >
          {value}
        </motion.span>
      </AnimatePresence>
    </span>
  )
}
