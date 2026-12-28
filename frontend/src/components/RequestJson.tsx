import { Check, Copy } from 'lucide-react'
import { useState } from 'react'

/** The exact request behind the result, for anyone who wants to check it. */
export function RequestJson({ criteria }: { criteria: object[] }) {
  const [copied, setCopied] = useState(false)
  const text = JSON.stringify({ criteria }, null, 2)

  async function copy() {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <details className="mt-4 rounded-xl border border-border bg-surface">
      <summary className="rounded-xl px-4 py-3 font-medium text-sm">
        API request <span className="font-normal text-muted-foreground">POST /count</span>
      </summary>
      <div className="relative border-border border-t">
        <pre className="overflow-x-auto p-4 text-sm leading-relaxed">{text}</pre>
        <button
          className="absolute top-3 right-3 flex items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-sm hover:bg-muted"
          onClick={copy}
          type="button"
        >
          {copied ? <Check aria-hidden className="size-4" /> : <Copy aria-hidden className="size-4" />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </details>
  )
}
