import { animate, useReducedMotion } from 'motion/react'
import { useEffect, useState } from 'react'

export function CountUp({ to }: { to: number }) {
  const still = useReducedMotion()
  const [shown, setShown] = useState(still ? to : 0)

  useEffect(() => {
    if (still) return
    const controls = animate(0, to, {
      duration: 0.9,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (value) => setShown(Math.round(value)),
    })
    return () => controls.stop()
  }, [still, to])

  // Screen readers get the final number once, not every frame.
  return (
    <>
      <span aria-hidden>{shown.toLocaleString('en')}</span>
      <span className="sr-only">{to}</span>
    </>
  )
}
