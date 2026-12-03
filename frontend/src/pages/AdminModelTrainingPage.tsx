import { useCallback, useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Brain, Loader2, CheckCircle2, AlertTriangle, Cloud, Cpu, Database, Layers } from 'lucide-react'
import { Card } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { NeuralTrainingViz } from '../components/training/NeuralTrainingViz'
import { api, type TrainingRun, type TrainingStatus } from '../lib/api'

function metricStr(m: TrainingRun['metrics'], key: string, fallback = '—') {
  const v = m?.[key]
  if (v === undefined || v === null) return fallback
  if (typeof v === 'number') return v.toLocaleString()
  return String(v)
}

const PIPELINE_STEPS = [
  { id: 'exporting', label: 'Label export' },
  { id: 'uploading', label: 'Package' },
  { id: 'training', label: 'Cloud GPU' },
  { id: 'deploying', label: 'Deploy weights' },
  { id: 'completed', label: 'Live' },
] as const

function stepIndex(phase: string) {
  const i = PIPELINE_STEPS.findIndex((s) => s.id === phase)
  return i >= 0 ? i : 0
}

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
    if (!status?.activeRunId) return
    api.trainingRun(status.activeRunId).then(setRun).catch(() => {})
  }, [status?.activeRunId])

  useEffect(() => {
    if (!run || run.phase === 'completed' || run.phase === 'failed') return
    const id = setInterval(() => {
      api.trainingRun(run.id).then(setRun).catch(() => {})
    }, 1500)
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

  const trainingActive =
    run && run.phase !== 'completed' && run.phase !== 'failed' && run.status !== 'failed'
  const m = run?.metrics ?? {}
  const activeStep = stepIndex(run?.phase ?? 'exporting')

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-black">Model training</h1>
        <p className="mt-1 text-sm text-app-muted">
          Self-learning damage model — feedback labels fine-tune YOLO11 on Modal cloud GPU (no S3 required).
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
                {status.pendingCount} pending review · {status.runsCompleted}
                {status.maxRuns > 0 ? `/${status.maxRuns}` : ''} training runs
                {status.maxRuns === 0 ? ' (no limit)' : ''}
              </p>
              <p className="mt-2 text-xs text-app-muted">
                S3 (optional): {status.s3Configured ? 'connected' : 'skipped'} · Modal GPU:{' '}
                {status.modalConfigured ? 'credentials on server' : 'not configured'}
              </p>
              {status.message && <p className="mt-2 text-sm text-amber-800">{status.message}</p>}
            </div>
          </div>
          <div className="mt-6 flex flex-wrap gap-3">
            <Button variant="secondary" onClick={backfill} disabled={busy || !!trainingActive}>
              Import from existing analyses
            </Button>
            <Button variant="primary" onClick={start} disabled={busy || !status.canStart || !!trainingActive}>
              Start cloud training
            </Button>
          </div>
        </Card>
      )}

      <AnimatePresence>
        {(trainingActive || (run && run.phase === 'completed')) && run && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {PIPELINE_STEPS.map((step, i) => {
                const done = i < activeStep || run.phase === 'completed'
                const current = i === activeStep && run.phase !== 'completed'
                return (
                  <div
                    key={step.id}
                    className={`rounded-full px-3 py-1 text-xs font-medium ${
                      done
                        ? 'bg-emerald-100 text-emerald-800'
                        : current
                          ? 'bg-violet-100 text-violet-900 ring-2 ring-violet-300'
                          : 'bg-black/[0.04] text-app-muted'
                    }`}
                  >
                    {step.label}
                  </div>
                )
              })}
            </div>

            <div className="grid gap-4 lg:grid-cols-5">
              <div className="lg:col-span-3">
                <NeuralTrainingViz
                  progressPct={run.progressPct}
                  phase={run.phase}
                  epochsCurrent={run.epochsCurrent}
                  epochsTotal={run.epochsTotal}
                  message={run.message}
                  metrics={run.metrics}
                  active={!!trainingActive}
                />
              </div>

              <div className="space-y-3 lg:col-span-2">
                <Card className="border-violet-100 bg-violet-50/50">
                  <div className="flex items-center gap-2 text-sm font-medium text-violet-900">
                    <Cloud className="h-4 w-4" />
                    Cloud compute
                  </div>
                  <ul className="mt-2 space-y-1.5 text-xs text-violet-950/80">
                    <li>Provider: {metricStr(m, 'cloud', 'Modal')}</li>
                    <li>GPU: {metricStr(m, 'gpu', 'NVIDIA T4')}</li>
                    <li>Region: {metricStr(m, 'region', 'Modal managed')}</li>
                    <li>Transport: {metricStr(m, 'transport', 'direct ZIP to GPU')}</li>
                    <li>GPU time: {metricStr(m, 'gpuSeconds', '…')} sec</li>
                  </ul>
                </Card>

                <Card>
                  <div className="flex items-center gap-2 text-sm font-medium text-black">
                    <Layers className="h-4 w-4" />
                    Model & weights
                  </div>
                  <ul className="mt-2 space-y-1.5 text-xs text-app-muted">
                    <li>Architecture: {metricStr(m, 'model', 'YOLO11')}</li>
                    <li>Parameters: {metricStr(m, 'parameterCount', '~3.16M')}</li>
                    <li>Weights updated: {metricStr(m, 'weightsTouched', '…')}</li>
                    <li>Trainer: {metricStr(m, 'trainer', 'modal')}</li>
                    <li>Mode: {metricStr(m, 'mode', run.status)}</li>
                  </ul>
                </Card>

                <Card>
                  <div className="flex items-center gap-2 text-sm font-medium text-black">
                    <Database className="h-4 w-4" />
                    Feedback dataset
                  </div>
                  <ul className="mt-2 space-y-1.5 text-xs text-app-muted">
                    <li>Labels: {metricStr(m, 'labelCount', metricStr(m, 'samples', '—'))}</li>
                    <li>Images: {metricStr(m, 'uniqueImages', metricStr(m, 'sampleImages', '—'))}</li>
                    <li>ZIP size: {typeof m.datasetBytes === 'number' ? `${(m.datasetBytes / 1024).toFixed(1)} KB` : '—'}</li>
                    <li>Categories: {Array.isArray(m.categories) ? (m.categories as string[]).join(', ') : '—'}</li>
                  </ul>
                </Card>

                <Card>
                  <div className="flex items-center gap-2 text-sm font-medium text-black">
                    <Cpu className="h-4 w-4" />
                    Training status
                  </div>
                  <div className="mt-2 flex items-center gap-2 text-sm text-app-muted">
                    {trainingActive && <Loader2 className="h-4 w-4 animate-spin" />}
                    <span>{run.message}</span>
                  </div>
                  <p className="mt-1 text-xs uppercase tracking-wide text-app-muted">{run.phase}</p>
                </Card>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {run && run.phase === 'completed' && (
        <Card className="border-emerald-200 bg-emerald-50">
          <motion.p
            initial={{ scale: 0.98, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            className="flex items-center gap-2 font-medium text-emerald-800"
          >
            <CheckCircle2 className="h-5 w-5" />
            Training complete — cloud weights deployed and inference reloaded.
          </motion.p>
          {typeof m.inferenceReloaded !== 'undefined' && (
            <p className="mt-2 text-xs text-emerald-900/80">
              Production file: best.pt ({metricStr(m, 'productionWeightsBytes', '')} bytes)
            </p>
          )}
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