import { useCallback, useEffect, useState } from 'react'
import { Card } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { Input, Select } from '../components/ui/Input'
import { Settings, Shield, Cpu, Globe, Database, Info } from 'lucide-react'
import { api, type AdminSettingsPayload } from '../lib/api'

const LABELS: Record<string, string> = {
  mao_arv_rule_pct: 'MAO ARV rule (0–1, e.g. 0.7 = 70%)',
  wholesale_fee: 'Wholesale fee ($)',
  closing_cost_pct: 'Closing cost % (decimal)',
  selling_cost_pct: 'Selling cost % (decimal)',
  cosmetic_base_per_sqft: 'Cosmetic refresh $/sqft (base)',
  cosmetic_annual_increase_pct: 'Cosmetic annual increase (decimal)',
  cosmetic_base_year: 'Cosmetic base year',
  contingency_pct: 'Contingency % (decimal)',
  flip_min_roi: 'Min ROI for flip strategy (%)',
  flip_min_profit: 'Min profit for flip ($)',
  gemini_model: 'Gemini model name',
  gemini_max_images: 'Max photos for detailed AI scan',
  gemini_rpm_limit: 'Gemini rate limit (req/min)',
  ai_vision_enabled: 'AI vision enabled',
  upload_max_files: 'Max upload files per batch',
  upload_max_mb: 'Max file size (MB)',
  rentcast_enabled: 'RentCast market data enabled',
  rentcast_max_radius_miles: 'Comps search radius (miles)',
  comp_sqft_tolerance: 'Sqft tolerance for comps',
  default_market_region: 'Default market region',
  access_token_expire_minutes: 'Login token expiry (minutes)',
  registration_open: 'Allow new signups',
  default_registration_role: 'Default role for new users',
}

const GROUP_TITLES: Record<string, string> = {
  deal: 'Deal parameters',
  ai: 'AI / CV',
  upload: 'Upload limits',
  market: 'Market data',
  app: 'App & security',
}

export function AdminSettingsPage() {
  const [data, setData] = useState<AdminSettingsPayload | null>(null)
  const [draft, setDraft] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)

  const load = useCallback(() => {
    api.adminSettings().then((d) => {
      setData(d)
      const next: Record<string, string> = {}
      for (const [k, v] of Object.entries(d.values)) {
        next[k] = typeof v === 'boolean' ? (v ? 'true' : 'false') : String(v)
      }
      setDraft(next)
    }).catch((e) => setError(e.message))
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const save = async () => {
    setBusy(true)
    setError('')
    setSaved(false)
    try {
      const values: Record<string, unknown> = {}
      if (!data) return
      for (const key of Object.keys(data.values)) {
        const raw = draft[key]
        const prev = data.values[key]
        if (typeof prev === 'boolean') {
          values[key] = raw === 'true'
        } else if (typeof prev === 'number') {
          values[key] = Number(raw)
        } else if (Array.isArray(prev)) {
          values[key] = raw.split(',').map((s) => s.trim()).filter(Boolean)
        } else {
          values[key] = raw
        }
      }
      const updated = await api.adminSettingsPatch({ values })
      setData(updated)
      setSaved(true)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Save failed')
    } finally {
      setBusy(false)
    }
  }

  const reset = async () => {
    if (!confirm('Reset all settings to defaults?')) return
    setBusy(true)
    setError('')
    try {
      const updated = await api.adminSettingsReset()
      setData(updated)
      const next: Record<string, string> = {}
      for (const [k, v] of Object.entries(updated.values)) {
        next[k] = typeof v === 'boolean' ? (v ? 'true' : 'false') : String(v)
      }
      setDraft(next)
      setSaved(true)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Reset failed')
    } finally {
      setBusy(false)
    }
  }

  const renderField = (key: string, value: unknown) => {
    const label = LABELS[key] ?? key
    if (typeof value === 'boolean' || key === 'ai_vision_enabled' || key === 'registration_open' || key === 'rentcast_enabled') {
      return (
        <Select
          key={key}
          label={label}
          value={draft[key] ?? 'true'}
          onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))}
          options={[
            { value: 'true', label: 'Yes / On' },
            { value: 'false', label: 'No / Off' },
          ]}
        />
      )
    }
    if (key === 'default_registration_role') {
      return (
        <Select
          key={key}
          label={label}
          value={draft[key] ?? 'investor'}
          onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))}
          options={[
            { value: 'investor', label: 'Investor' },
            { value: 'agent', label: 'Agent' },
          ]}
        />
      )
    }
    if (key === 'default_market_region') {
      return (
        <Select
          key={key}
          label={label}
          value={draft[key] ?? 'texas'}
          onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))}
          options={[
            { value: 'texas', label: 'Texas' },
            { value: 'california', label: 'California' },
            { value: 'florida', label: 'Florida' },
          ]}
        />
      )
    }
    if (key === 'gemini_model') {
      return (
        <Input
          key={key}
          label={label}
          value={draft[key] ?? ''}
          onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))}
        />
      )
    }
    return (
      <Input
        key={key}
        label={label}
        type="number"
        step={key.includes('pct') || key === 'mao_arv_rule_pct' ? '0.01' : '1'}
        value={draft[key] ?? ''}
        onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))}
      />
    )
  }

  if (!data) {
    return <p className="text-sm text-app-muted">Loading settings…</p>
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-black">System Settings</h1>
        <p className="mt-1 text-sm text-app-muted">
          Saved in the database and applied to analysis, uploads, and signups. API keys stay in server env only.
        </p>
      </div>

      {error && <Card className="border-red-200 bg-red-50 text-sm text-red-800">{error}</Card>}
      {saved && <Card className="border-emerald-200 bg-emerald-50 text-sm text-emerald-800">Settings saved.</Card>}

      <Card>
        <div className="flex items-center gap-3">
          <Info className="h-5 w-5 text-app-subtle" />
          <h2 className="font-medium text-black">System status (read-only)</h2>
        </div>
        <ul className="mt-3 grid gap-1 text-sm text-app-muted sm:grid-cols-2">
          <li>Version: {data.system.appVersion}</li>
          <li>Damage model: {data.system.damageModel}</li>
          <li>Gemini key: {data.system.geminiConfigured ? 'configured' : 'missing'}</li>
          <li>AI vision toggle: {data.system.geminiEnabled ? 'on' : 'off'}</li>
          <li>RentCast key: {data.system.rentcastConfigured ? 'configured' : 'missing'}</li>
          <li>Market data toggle: {data.system.rentcastEnabled ? 'on' : 'off'}</li>
          <li>Database: {data.system.database}</li>
          <li>Users: {data.system.totalUsers} · Properties: {data.system.totalProperties}</li>
          <li>Uptime: {Math.floor(data.system.uptimeSeconds / 60)} min</li>
        </ul>
      </Card>

      {Object.entries(data.groups).map(([group, keys]) => (
        <Card key={group}>
          <SettingsGroupHeader group={group} />
          <div className="mt-6 space-y-4">
            {keys.map((key) => renderField(key, data.values[key]))}
          </div>
        </Card>
      ))}

      {data.recentAudit.length > 0 && (
        <Card>
          <h2 className="font-medium text-black">Recent changes (audit)</h2>
          <ul className="mt-3 max-h-48 space-y-2 overflow-y-auto text-xs text-app-muted">
            {data.recentAudit.map((a) => (
              <li key={a.id}>
                <span className="font-medium text-black">{a.settingKey}</span> · {a.createdAt.slice(0, 19)}Z
              </li>
            ))}
          </ul>
        </Card>
      )}

      <div className="flex justify-end gap-3">
        <Button variant="ghost" onClick={reset} disabled={busy}>
          Reset to defaults
        </Button>
        <Button variant="primary" onClick={save} disabled={busy}>
          Save changes
        </Button>
      </div>
    </div>
  )
}

function SettingsGroupHeader({ group }: { group: string }) {
  const icon =
    group === 'deal' ? Settings : group === 'ai' ? Cpu : group === 'market' ? Globe : group === 'app' ? Shield : Database
  const Icon = icon
  return (
    <div className="flex items-center gap-3">
      <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-black/[0.04]">
        <Icon className="h-5 w-5 text-app-subtle" />
      </div>
      <h2 className="font-medium text-black">{GROUP_TITLES[group] ?? group}</h2>
    </div>
  )
}