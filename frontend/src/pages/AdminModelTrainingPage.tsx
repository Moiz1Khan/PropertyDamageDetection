import { useCallback, useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Brain, Loader2, CheckCircle2, AlertTriangle } from 'lucide-react'
import { Card } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { api, type TrainingRun, type TrainingStatus } from '../lib/api'

export function AdminModelTrainingPage() {
  const [status, setStatus] = useState<TrainingStatus | null>(null)
  const [run, setRun] = useState<TrainingRun | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const refresh = useCallback(() => {
    api.trainingStatus().then(setStatus).catch((e) => setError(e.message))
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  useEffect(() => {
    if (!run || run.phase === 'completed' || run.phase === 'failed') return
    const id = setInterval(() => {
      api.trainingRun(run.id).then(setRun).catch(() => {})
    }, 2000)
    return () => clearInterval(id)
  }, [run])

  const backfill = async () => {
    setBusy(true)
    setError('')
    try {
      await api.trainingBackfill()
      refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Backfill failed')
    } finally {
      setBusy(false)
    }
  }

  const start = async () => {
    setBusy(true)
    setError('')
    try {
      const started = await api.trainingStart()
      setRun(started)
      refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start training')
    } finally {
      setBusy(false)
    }
  }

  const trainingActive = run && run.phase !== 'completed' && run.phase !== 'failed' && run.status !== 'failed'

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-black">Model training</h1>
        <p className="mt-1 text-sm text-app-muted">
          Self-learn pipeline — export labels to S3, fine-tune damage weights (demo: max 4 runs).
        </p>
      </div>

      {error && (
        <Card className="border-amber-200 bg-amber-50 text-sm text-amber-900">{error}</Card>
      )}

      {status && (
        <Card>
          <div className="flex items-start gap-4">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-black text-white">
              <Brain className="h-6 w-6" />
            </div>
            <div className="flex-1">
              <p className="font-medium text-black">
                {status.readyCount} image labels ready (min {status.minSamples})
              </p>
              <p className="mt-1 text-sm text-app-muted">
                {status.pendingCount} pending admin review · {status.runsCompleted}/{status.maxRuns} training runs
                used
              </p>
              <p className="mt-2 text-xs text-app-muted">
                S3: {status.s3Configured ? 'connected' : 'not configured'} · Modal GPU:{' '}
                {status.modalConfigured ? 'ready' : 'not linked yet'}
              </p>
              {status.message && <p className="mt-2 text-sm text-amber-800">{status.message}</p>}
            </div>
          </div>
          <div className="mt-6 flex flex-wrap gap-3">
            <Button variant="secondary" onClick={backfill} disabled={busy || !!trainingActive}>
              Import from existing analyses
            </Button>
            <Button
              variant="primary"
              onClick={start}
              disabled={busy || !status.canStart || !!trainingActive}
            >
              Start training
            </Button>
          </div>
        </Card>
      )}

      <AnimatePresence>
        {trainingActive && run && (
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
          >
            <Card className="overflow-hidden border-black/10 bg-gradient-to-br from-neutral-50 to-white">
              <div className="flex items-center gap-3">
                <Loader2 className="h-6 w-6 animate-spin text-black" />
                <h2 className="font-medium text-black">Updating model weights…</h2>
              </div>
              <p className="mt-2 text-sm text-app-muted">{run.message}</p>
              <p className="mt-1 text-xs uppercase tracking-wide text-app-muted">{run.phase}</p>
              <div className="mt-4 h-3 overflow-hidden rounded-full bg-black/[0.06]">
                <motion.div
                  className="h-full rounded-full bg-black"
                  initial={{ width: 0 }}
                  animate={{ width: `${run.progressPct}%` }}
                  transition={{ type: 'spring', stiffness: 80, damping: 20 }}
                />
              </div>
              <p className="mt-2 text-right text-sm font-medium text-black">{run.progressPct}%</p>
              {run.epochsTotal > 0 && (
                <p className="text-center text-xs text-app-muted">
                  Epoch {run.epochsCurrent}/{run.epochsTotal}
                </p>
              )}
            </Card>
          </motion.div>
        )}
      </AnimatePresence>

      {run && run.phase === 'completed' && (
        <Card className="border-emerald-200 bg-emerald-50">
          <motion.p
            initial={{ scale: 0.95, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            className="flex items-center gap-2 font-medium text-emerald-800"
          >
            <CheckCircle2 className="h-5 w-5" />
            Training complete — production weights refreshed.
          </motion.p>
        </Card>
      )}

      {run && run.phase === 'failed' && (
        <Card className="border-red-200 bg-red-50 text-sm text-red-800">
          <p className="flex items-center gap-2 font-medium">
            <AlertTriangle className="h-5 w-5" />
            Training failed
          </p>
          <p className="mt-2">{run.message}</p>
        </Card>
      )}
    </div>
  )
}