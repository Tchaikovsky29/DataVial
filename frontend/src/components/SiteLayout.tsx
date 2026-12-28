import { ArrowRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '../lib/utils'

const LINKS = [
  { href: '/#how-it-works', label: 'How it works' },
  { href: '/pipeline/', label: 'Follow the data' },
  { href: '/#privacy', label: 'Privacy' },
  { href: '/docs', label: 'API docs' },
]

export function SiteLayout({ page, children }: { page: 'home' | 'pipeline' | 'try'; children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-border border-b bg-background">
        <nav aria-label="Main" className="mx-auto flex h-16 max-w-7xl items-center gap-8 px-5 sm:px-8">
          <a className="flex items-center gap-2 font-bold text-lg" href="/">
            <img alt="" className="size-7" src="/favicon.svg" />
            DataVial
          </a>
          <div className="ml-auto hidden items-center gap-7 md:flex">
            {LINKS.map(({ href, label }) => (
              <a
                aria-current={page === 'pipeline' && href === '/pipeline/' ? 'page' : undefined}
                className="font-medium text-muted-foreground text-sm hover:text-foreground aria-[current]:text-primary"
                href={href}
                key={href}
              >
                {label}
              </a>
            ))}
          </div>
          <TryLink className="ml-auto h-10 px-4 text-sm md:ml-0" current={page === 'try'} />
        </nav>
      </header>

      <main className="flex-1">{children}</main>

      <footer className="border-border border-t bg-surface">
        <div className="mx-auto flex max-w-7xl flex-col gap-6 px-5 py-10 text-muted-foreground text-sm sm:px-8 md:flex-row md:justify-between">
          <p className="max-w-xl">
            Every patient here is synthetic. Data: Coherent Data Set, MITRE, CC BY 4.0. Interface
            components from Kokonut UI and Bklit UI, MIT.
          </p>
          <div className="flex gap-6">
            {LINKS.map(({ href, label }) => (
              <a className="hover:text-foreground" href={href} key={href}>
                {label}
              </a>
            ))}
          </div>
        </div>
      </footer>
    </div>
  )
}

export function TryLink({ className, current = false }: { className?: string; current?: boolean }) {
  return (
    <a
      aria-current={current ? 'page' : undefined}
      className={cn(
        'group inline-flex items-center gap-2 rounded-xl bg-primary font-semibold text-white transition-colors hover:bg-primary-strong',
        className,
      )}
      href="/try/"
    >
      Try it out
      <ArrowRight aria-hidden className="size-4 transition-transform group-hover:translate-x-0.5" />
    </a>
  )
}
