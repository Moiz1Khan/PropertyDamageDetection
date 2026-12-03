import { useEffect } from 'react'
import { Button } from '../ui/Button'
import { AlertTriangle, X } from 'lucide-react'

type Props = {
  open: boolean
  notice: string
  addressLine: string
  onClose: () => void
}

export function AddressMarketNoticeModal({ open, notice, addressLine, onClose }: Props) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="market-only-title"
    >
      <div className="relative w-full max-w-lg rounded-2xl border border-amber-200 bg-white p-6 shadow-xl">
        <button
          type="button"
          className="absolute right-4 top-4 text-app-muted hover:text-black"
          onClick={onClose}
          aria-label="Close"
        >
          <X className="h-5 w-5" />
        </button>
        <div className="flex gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-amber-100 text-amber-700">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div>
            <h2 id="market-only-title" className="text-lg font-semibold text-black">
              Address-based comps only
            </h2>
            <p className="mt-1 text-sm text-app-muted">{addressLine}</p>
          </div>
        </div>
        <p className="mt-4 text-sm leading-relaxed text-black">{notice}</p>
        <ul className="mt-3 list-inside list-disc space-y-1 text-sm text-app-muted">
          <li>Sale and rental comps come from market data tied to this address and size.</li>
          <li>Rehab, ARV, MAO, profit, ROI, and rank need at least one valid property photo.</li>
          <li>Actual value and repair costs can differ once condition is verified on photos.</li>
        </ul>
        <div className="mt-6 flex justify-end">
          <Button variant="primary" type="button" onClick={onClose}>
            I understand
          </Button>
        </div>
      </div>
    </div>
  )
}