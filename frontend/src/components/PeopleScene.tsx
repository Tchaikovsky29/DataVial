import { AnimatePresence, motion, useMotionValueEvent, useScroll } from 'motion/react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

const CAPTIONS = [
  { title: 'Every dot is a patient.', text: 'This is everyone in the research store.' },
  { title: 'Keep those with type 2 diabetes.', text: 'Everyone else goes dark.' },
  { title: 'Who started metformin as adults.', text: 'Age is worked out on the real date, before any dates are shifted.' },
  {
    title: 'With a high HbA1c afterwards.',
    text: 'That is the answer. The dots are lit at random, because this page was only told how many, never who.',
  },
]

/** The scene is this tall so that there is room to scroll through it. */
export const SCENE_HEIGHT = 'h-[420vh]'

/** Share of the scroll spent resting on each caption rather than changing. */
const REST = 0.45
const DIM = 0.1

interface Dot {
  /** The step at which this dot goes dark, or one past the last if it stays. */
  leavesAt: number
  /** Spreads departures over the step, from 0 to 1. */
  delay: number
}

/** Pinned while the page scrolls, dimming one dot for each patient ruled out. */
export function PeopleScene({ counts }: { counts: number[] }) {
  const section = useRef<HTMLElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [step, setStep] = useState(0)
  const [shown, setShown] = useState(counts[0])
  const dots = useMemo(() => makeDots(counts), [counts])
  const { scrollYProgress } = useScroll({ target: section, offset: ['start start', 'end end'] })

  const update = useCallback(
    (scrolled: number) => {
      const position = stagePosition(scrolled, counts.length)
      const from = Math.floor(position)
      const to = Math.min(from + 1, counts.length - 1)
      setStep(Math.round(position))
      setShown(Math.round(counts[from] + (counts[to] - counts[from]) * (position - from)))
      if (canvas.current) draw(canvas.current, dots, position, counts.length - 1)
    },
    [counts, dots],
  )

  useMotionValueEvent(scrollYProgress, 'change', update)

  useEffect(() => {
    const element = canvas.current
    if (!element) return
    const observer = new ResizeObserver(() => update(scrollYProgress.get()))
    observer.observe(element)
    return () => observer.disconnect()
  }, [scrollYProgress, update])

  return (
    <section
      aria-label="How 3 criteria narrow the patients down"
      className={`relative bg-deep text-white ${SCENE_HEIGHT}`}
      ref={section}
    >
      <ol className="sr-only">
        {CAPTIONS.map(({ title }, index) => (
          <li key={title}>
            {title} {counts[index]} patients.
          </li>
        ))}
      </ol>
      <div
        aria-hidden
        className="sticky top-16 mx-auto grid h-[calc(100svh-4rem)] max-w-7xl grid-rows-[auto_1fr] gap-6 px-5 py-8 sm:px-8 lg:grid-cols-[4fr_7fr] lg:grid-rows-1 lg:gap-14 lg:py-14"
      >
        <div className="flex flex-col lg:justify-center">
          <p className="font-bold text-7xl leading-none tracking-tight tabular-nums sm:text-9xl">
            {shown.toLocaleString('en')}
          </p>
          <div className="mt-5 min-h-32 lg:mt-8 lg:min-h-48">
            <AnimatePresence initial={false} mode="wait">
              <motion.div
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                initial={{ opacity: 0, y: 10 }}
                key={step}
                transition={{ duration: 0.18 }}
              >
                <p className="text-balance font-bold text-2xl tracking-tight sm:text-4xl">{CAPTIONS[step].title}</p>
                <p className="mt-3 max-w-md text-deep-muted sm:text-lg">{CAPTIONS[step].text}</p>
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
        <canvas className="size-full min-h-0" ref={canvas} />
      </div>
    </section>
  )
}

/** Turns scroll progress into a step, holding still for a while at each one. */
function stagePosition(scrolled: number, stages: number): number {
  const position = Math.min(scrolled * stages, stages - 1e-6)
  const stage = Math.floor(position)
  if (stage === stages - 1) return stage
  return stage + Math.max(0, (position - stage - REST) / (1 - REST))
}

/** Which dots stay lit is random: the API gives counts, so nothing here knows. */
function makeDots(counts: number[]): Dot[] {
  const order = Array.from({ length: counts[0] }, (_, index) => index)
  for (let i = order.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[order[i], order[j]] = [order[j], order[i]]
  }
  return order.map((rank) => {
    const leavesAt = counts.findIndex((count) => rank >= count)
    return { leavesAt: leavesAt === -1 ? counts.length : leavesAt, delay: Math.random() }
  })
}

function draw(canvas: HTMLCanvasElement, dots: Dot[], position: number, lastStep: number) {
  const context = canvas.getContext('2d')
  const { clientWidth: width, clientHeight: height } = canvas
  if (!context || width === 0 || height === 0) return
  const ratio = Math.min(window.devicePixelRatio || 1, 2)
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio)
    canvas.height = Math.round(height * ratio)
  }
  context.setTransform(ratio, 0, 0, ratio, 0, 0)
  context.clearRect(0, 0, width, height)

  const columns = Math.ceil(Math.sqrt((dots.length * width) / height))
  const gap = Math.min(width / columns, height / Math.ceil(dots.length / columns))
  const finale = Math.max(0, position - lastStep + 1)
  context.fillStyle = getComputedStyle(canvas).getPropertyValue('--glow')

  dots.forEach(({ leavesAt, delay }, index) => {
    // Between steps, each dot fades over a short window that starts at its delay.
    const through = Math.min(1, Math.max(0, (position - (leavesAt - 1)) * 1.6 - delay * 0.6))
    const stays = leavesAt > lastStep
    context.globalAlpha = stays ? 1 : 1 - (1 - DIM) * through
    context.beginPath()
    context.arc(
      (index % columns) * gap + gap / 2,
      Math.floor(index / columns) * gap + gap / 2,
      gap * (stays ? 0.3 + 0.22 * finale : 0.3),
      0,
      Math.PI * 2,
    )
    context.fill()
  })
  context.globalAlpha = 1
}
