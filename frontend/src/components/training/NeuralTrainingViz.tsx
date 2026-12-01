import { useEffect, useMemo, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'

type Metrics = Record<string, unknown> | undefined

type Props = {
  progressPct: number
  phase: string
  epochsCurrent: number
  epochsTotal: number
  message: string
  metrics?: Metrics
  active: boolean
}

const LAYERS = [
  { id: 'input', label: 'Input pixels', count: 7, x: 8 },
  { id: 'conv1', label: 'Conv blocks', count: 9, x: 32 },
  { id: 'conv2', label: 'Feature maps', count: 11, x: 56 },
  { id: 'head', label: 'Damage head', count: 7, x: 80 },
]

function nodeY(i: number, n: number) {
  const span = 72
  const start = 14
  if (n <= 1) return 50
  return start + (i / (n - 1)) * span
}

type Spark = { id: number; layer: number; lane: number }

export function NeuralTrainingViz({ progressPct, phase, epochsCurrent, epochsTotal, message, metrics, active }: Props) {
  const [sparks, setSparks] = useState<Spark[]>([])
  const weightsTouched = typeof metrics?.weightsTouched === 'number' ? metrics.weightsTouched : 0
  const neuralPhase = String(metrics?.neuralPhase ?? (active ? 'forward' : 'idle'))

  const edges = useMemo(() => {
    const out: { key: string; x1: number; y1: number; x2: number; y2: number }[] = []
    for (let li = 0; li < LAYERS.length - 1; li++) {
      const a = LAYERS[li]
      const b = LAYERS[li + 1]
      for (let i = 0; i < a.count; i += 2) {
        for (let j = 0; j < b.count; j += 2) {
          out.push({
            key: `${li}-${i}-${j}`,
            x1: a.x,
            y1: nodeY(i, a.count),
            x2: b.x,
            y2: nodeY(j, b.count),
          })
        }
      }
    }
    return out
  }, [])

  useEffect(() => {
    if (!active) return
    const tick = setInterval(() => {
      const layer = Math.floor(Math.random() * (LAYERS.length - 1))
      setSparks((prev) => [
        ...prev.slice(-18),
        { id: Date.now() + Math.random(), layer, lane: Math.floor(Math.random() * 6) },
      ])
    }, 280)
    return () => clearInterval(tick)
  }, [active])

  const pulse = 0.35 + (progressPct / 100) * 0.65 + (epochsCurrent / Math.max(1, epochsTotal)) * 0.2

  return (
    <div className="relative overflow-hidden rounded-2xl border border-black/[0.08] bg-gradient-to-b from-[#0a0a12] to-[#14141f] p-4 text-white shadow-inner">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="uppercase tracking-widest text-white/50">Neural weight flow</span>
        <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 font-medium text-emerald-300">
          {neuralPhase}
        </span>
      </div>

      <svg viewBox="0 0 100 100" className="h-44 w-full sm:h-52" role="img" aria-label="Neural network training visualization">
        <defs>
          <linearGradient id="edgeGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.1" />
            <stop offset="50%" stopColor="#a78bfa" stopOpacity={0.35 + pulse * 0.4} />
            <stop offset="100%" stopColor="#34d399" stopOpacity="0.25" />
          </linearGradient>
        </defs>

        {edges.map((e) => (
          <motion.line
            key={e.key}
            x1={e.x1}
            y1={e.y1}
            x2={e.x2}
            y2={e.y2}
            stroke="url(#edgeGrad)"
            strokeWidth={0.15 + pulse * 0.12}
            initial={{ opacity: 0.15 }}
            animate={{ opacity: active ? 0.25 + pulse * 0.55 : 0.12 }}
          />
        ))}

        {LAYERS.map((layer) =>
          Array.from({ length: layer.count }).map((_, i) => (
            <motion.circle
              key={`${layer.id}-${i}`}
              cx={layer.x}
              cy={nodeY(i, layer.count)}
              r={1.1 + (active ? 0.35 : 0)}
              fill={active ? '#c4b5fd' : '#6b7280'}
              animate={
                active
                  ? {
                      scale: [1, 1.15 + pulse * 0.2, 1],
                      opacity: [0.55, 1, 0.7],
                    }
                  : { opacity: 0.45 }
              }
              transition={{ duration: 1.2, repeat: active ? Infinity : 0, delay: i * 0.06 }}
            />
          )),
        )}

        <AnimatePresence>
          {sparks.map((s) => {
            const from = LAYERS[s.layer]
            const to = LAYERS[s.layer + 1]
            const y1 = nodeY(s.lane % from.count, from.count)
            const y2 = nodeY((s.lane + 2) % to.count, to.count)
            return (
              <motion.circle
                key={s.id}
                r={0.9}
                fill="#38bdf8"
                initial={{ cx: from.x, cy: y1, opacity: 0.9 }}
                animate={{ cx: to.x, cy: y2, opacity: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.85, ease: 'easeInOut' }}
              />
            )
          })}
        </AnimatePresence>
      </svg>

      <div className="mt-1 grid grid-cols-2 gap-2 text-[11px] text-white/70 sm:grid-cols-4">
        {LAYERS.map((l) => (
          <motion.div
            key={l.id}
            className="rounded-lg border border-white/10 bg-white/5 px-2 py-1.5"
            animate={active ? { borderColor: 'rgba(167,139,250,0.45)' } : {}}
          >
            <p className="text-white/45">{l.label}</p>
            <p className="font-medium text-white">{l.count} nodes</p>
          </motion.div>
        ))}
      </div>

      <div className="mt-3 space-y-1">
        <div className="flex justify-between text-xs text-white/60">
          <span>{phase}</span>
          <span>
            Epoch {epochsCurrent}/{epochsTotal || '—'}
          </span>
        </div>
        <div className="h-1.5 overflow-hidden rounded-full bg-white/10">
          <motion.div
            className="h-full rounded-full bg-gradient-to-r from-violet-400 to-emerald-400"
            animate={{ width: `${progressPct}%` }}
          />
        </div>
        <p className="line-clamp-2 text-xs text-violet-200/90">{message}</p>
        {weightsTouched > 0 && (
          <p className="text-[11px] text-white/50">
            Parameters touched: {(weightsTouched / 1_000_000).toFixed(2)}M / ~3.16M
          </p>
        )}
      </div>
    </div>
  )
}