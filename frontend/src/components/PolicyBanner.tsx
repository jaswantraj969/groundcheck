import type { Point } from '../api/types.ts'

// States what was measured for the active operating point, with its source and caveat.
// It never promises an error rate (ADR-0014).
export function PolicyBanner({ point, supportNote }: { point: Point; supportNote: string }) {
  return (
    <div aria-label="Answer policy" className="rounded border border-slate-200 bg-slate-50 p-3 text-sm">
      <p>
        <strong>This workspace&apos;s answer setting:</strong> {point.statement}.
      </p>
      <p className="mt-1 text-xs text-slate-600">{supportNote}</p>
    </div>
  )
}
