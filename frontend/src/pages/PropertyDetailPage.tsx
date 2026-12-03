import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Card } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { Badge, StatusBadge } from '../components/ui/Badge'
import {
  ArrowLeft,
  Download,
  MapPin,
  AlertTriangle,
  Home,
  Target,
  Calendar,
  Ruler,
  Bed,
  Bath,
  RefreshCw,
  Trash2,
} from 'lucide-react'
import { formatCurrency, formatPercent, strategyLabels } from '../data/mockData'
import { api, type ApiProperty } from '../lib/api'
import { askingExceedsMao, displayListPrice } from '../lib/dealDisplay'
import { PhotoInspection } from '../components/property/PhotoInspection'
import { AddressMarketNoticeModal } from '../components/property/AddressMarketNoticeModal'

const DEFAULT_MARKET_NOTICE =
  'Comparable sales and rentals are matched to this address and size. They do not reflect visible property condition until you upload valid interior or exterior photos.'

const money = (v: number | null | undefined, suffix = '') => (v == null ? 'n/a' : `${formatCurrency(v)}${suffix}`)

const severityVariant = {
  low: 'success' as const,
  medium: 'warning' as const,
  high: 'danger' as const,
}

export function PropertyDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [property, setProperty] = useState<ApiProperty | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [marketNoticeOpen, setMarketNoticeOpen] = useState(false)

  const load = () => {
    if (!id) return
    setLoading(true)
    api
      .property(id)
      .then(setProperty)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [id])

  useEffect(() => {
    if (!property || property.dealMetricsAvailable !== false) return
    const key = `marketNotice:${property.id}`
    if (!sessionStorage.getItem(key)) {
      setMarketNoticeOpen(true)
      sessionStorage.setItem(key, '1')
    }
  }, [property])

  const reanalyze = async () => {
    if (!id) return
    setBusy(true)
    try {
      const res = await api.analyze(id)
      setProperty(res.property)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Re-analysis failed')
    } finally {
      setBusy(false)
    }
  }

  const download = async () => {
    if (!id) return
    setBusy(true)
    try {
      await api.downloadReport(id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Download failed')
    } finally {
      setBusy(false)
    }
  }

  const changeRoom = async (index: number, room: string) => {
    if (!id || !property) return
    const n = property.galleryImages?.length ?? 0
    const rooms = Array.from({ length: n }, (_, i) => property.imageRooms?.[i] ?? '')
    rooms[index] = room
    setBusy(true)
    setError('')
    try {
      const res = await api.setPhotoRooms(id, rooms)
      setProperty(res.property)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not update room')
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    if (!id || !property) return
    const label = `${property.address}, ${property.city}`
    if (!window.confirm(`Delete this property?\n\n${label}\n\nThis cannot be undone.`)) return
    setBusy(true)
    setError('')
    try {
      await api.deleteProperty(id)
      navigate('/dashboard/properties', { replace: true })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Delete failed')
      setBusy(false)
    }
  }

  if (loading) return <p className="text-sm text-app-muted">Loading property…</p>
  if (!property) return <p className="text-sm text-red-600">{error || 'Property not found'}</p>

  const listShown = displayListPrice(property)
  const totalCost = listShown + property.rehabCost
  const margin = property.arv - totalCost
  const photos = property.photoAnalyses ?? []
  const warnings = property.warnings ?? []
  const val = property.valuation ?? {}
  const nb = property.neighborhood
  const nbSrc = val.neighborhoodSources ?? {}
  const dealReady = property.dealMetricsAvailable !== false
  const marketNotice = property.marketDataOnlyNotice ?? val.marketDataOnlyNotice ?? DEFAULT_MARKET_NOTICE
  const addressLine = `${property.address}, ${property.city}, ${property.state}`
  const assessedPhotoIndexes = new Set(photos.filter((p) => p.status === 'assessed').map((p) => p.index))
  const damagesForDisplay = dealReady
    ? property.damages
    : property.damages.filter((d) => d.imageIndex != null && assessedPhotoIndexes.has(d.imageIndex))

  return (
  <div className="space-y-8">
      <AddressMarketNoticeModal
        open={marketNoticeOpen}
        notice={marketNotice}
        addressLine={addressLine}
        onClose={() => setMarketNoticeOpen(false)}
      />
      {error && (
        <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>
      )}
      <div>
        <Link
          to="/dashboard/properties"
          className="mb-4 inline-flex items-center gap-2 text-sm text-app-muted hover:text-black"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to properties
        </Link>
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 sm:gap-3">
              <h1 className="text-xl font-semibold tracking-tight text-black sm:text-2xl">{property.address}</h1>
              <StatusBadge
                status={
                  property.status as 'complete' | 'analyzing' | 'draft' | 'needs_photos'
                }
              />
              {dealReady && <Badge variant="info">Score {property.rankScore}/100</Badge>}
            </div>
            <p className="mt-2 flex flex-wrap items-center gap-4 text-sm text-app-muted">
              <span className="flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5" />
                {property.city}, {property.state}
                {property.zip_code ? ` ${property.zip_code}` : ''}
              </span>
              <span>{property.type}</span>
              <span className="flex items-center gap-1">
                <Bed className="h-3.5 w-3.5" /> {property.beds} bed
              </span>
              <span className="flex items-center gap-1">
                <Bath className="h-3.5 w-3.5" /> {property.baths} bath
              </span>
              <span className="flex items-center gap-1">
                <Ruler className="h-3.5 w-3.5" /> {property.sqft.toLocaleString()} sqft
              </span>
              <span className="flex items-center gap-1">
                <Calendar className="h-3.5 w-3.5" /> Added {property.createdAt}
              </span>
            </p>
          </div>
          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row">
            <Button variant="secondary" onClick={reanalyze} className="w-full sm:w-auto" disabled={busy}>
              <RefreshCw className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`} />
              Re-run AI
            </Button>
            <Button variant="secondary" to="/dashboard/compare" className="w-full sm:w-auto">
              Compare
            </Button>
            <Button
              variant="primary"
              onClick={download}
              className="w-full sm:w-auto"
              disabled={busy || !dealReady}
              title={
                dealReady
                  ? undefined
                  : 'Upload at least one valid property photo to download a full report'
              }
            >
              <Download className="h-4 w-4" />
              Download Report
            </Button>
            <Button
              variant="ghost"
              onClick={remove}
              className="w-full border border-red-200 text-red-600 hover:bg-red-50 sm:w-auto"
              disabled={busy}
            >
              <Trash2 className="h-4 w-4" />
              Delete
            </Button>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>
      )}

      {warnings.length > 0 && (
        <div className="space-y-1 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <p className="flex items-center gap-2 font-medium">
            <AlertTriangle className="h-4 w-4" /> Check before relying on these numbers
          </p>
          {warnings.map((w) => (
            <p key={w}>• {w}</p>
          ))}
        </div>
      )}

      {!dealReady && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-4 text-sm text-amber-950">
          <p className="font-medium">Deal numbers are not available yet</p>
          <p className="mt-2">{marketNotice}</p>
          <button
            type="button"
            className="mt-3 text-sm font-medium text-amber-900 underline"
            onClick={() => setMarketNoticeOpen(true)}
          >
            Why am I seeing comps without rehab or ROI?
          </button>
        </div>
      )}

      {dealReady ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              label: 'List / Ask',
              value: formatCurrency(property.listPrice),
              sub: askingExceedsMao(property)
                ? `Above max offer ${formatCurrency(property.maxOffer)} — profit/ROI at ask`
                : undefined,
            },
            { label: 'Max Offer', value: formatCurrency(property.maxOffer), highlight: true },
            { label: 'Est. Profit', value: formatCurrency(property.profit), green: true },
            { label: 'ROI', value: formatPercent(property.roi), green: true },
          ].map(({ label, value, highlight, green, sub }) => (
            <Card key={label} padding="sm">
              <p className="text-xs text-app-muted">{label}</p>
              <p
                className={`mt-1 text-xl font-semibold ${green ? 'text-emerald-600' : highlight ? 'text-black' : 'text-black'}`}
              >
                {value}
              </p>
              {sub && <p className="mt-1 text-xs text-amber-800">{sub}</p>}
            </Card>
          ))}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <Card padding="sm">
            <p className="text-xs text-app-muted">List / Asking price (your entry)</p>
            <p className="mt-1 text-xl font-semibold text-black">{formatCurrency(property.listPrice)}</p>
            <p className="mt-1 text-xs text-app-muted">AI deal metrics unlock after a valid property photo is assessed.</p>
          </Card>
          <Card padding="sm">
            <p className="text-xs font-semibold uppercase tracking-wider text-app-muted">Property details you entered</p>
            <dl className="mt-3 space-y-2 text-sm">
              {[
                ['Address', `${property.address}, ${property.city}, ${property.state}`],
                ['ZIP', property.zip_code || '—'],
                ['Type', property.type],
                ['Beds / baths', `${property.beds} / ${property.baths}`],
                ['Sqft', property.sqft.toLocaleString()],
                ['Year built', property.yearBuilt != null ? String(property.yearBuilt) : '—'],
                ['Notes', property.notes?.trim() ? property.notes : '—'],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4 border-b border-black/[0.06] pb-2 last:border-0">
                  <dt className="text-app-muted">{label}</dt>
                  <dd className="max-w-[60%] text-right text-black">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          {photos.length === 0 && (
            <div className="overflow-hidden rounded-2xl border border-black/[0.06] shadow-sm">
              <img
                src={property.imageUrl}
                alt={property.address}
                className="aspect-[4/3] w-full object-cover sm:aspect-[21/9]"
              />
            </div>
          )}

          {photos.length > 0 && (
            <Card>
              <h2 className="font-medium text-black">Photo Inspection</h2>
              <p className="mt-1 text-sm text-app-muted">
                {dealReady
                  ? 'Each assessed photo is inspected by our YOLO11 damage detection pipeline. Numbered boxes match the findings. Change a photo\'s room if it\'s wrong — the estimate updates.'
                  : 'Uploaded photos are shown below. Damage boxes and findings appear only for photos that pass property validation and assessment.'}
              </p>
              <div className="mt-4 space-y-4">
                {photos.map((ph) => (
                  <PhotoInspection
                    key={ph.index}
                    photo={ph}
                    roomValue={property.imageRooms?.[ph.index] ?? ''}
                    onRoomChange={(room) => changeRoom(ph.index, room)}
                    disabled={busy}
                  />
                ))}
              </div>
            </Card>
          )}

          {(dealReady || damagesForDisplay.length > 0) && (
          <Card>
            <h2 className="flex items-center gap-2 font-medium text-black">
              <AlertTriangle className="h-4 w-4 text-amber-400" />
              Damage Detection (Computer Vision)
            </h2>
            <p className="mt-1 text-sm text-app-muted">
              {photos.length === 0
                ? 'No photos uploaded, so damage was not assessed. Add photos to get a damage-based rehab estimate.'
                : !dealReady
                  ? 'No assessed property photos yet — damage list is hidden until at least one photo is assessed.'
                  : damagesForDisplay.length > 0
                    ? `${damagesForDisplay.length} issue(s) found across assessed photo(s)`
                    : `No damage found in assessed photo(s).`}
            </p>
            <div className="mt-4 space-y-3">
              {damagesForDisplay.map((d, i) => (
                <div
                  key={i}
                  className="flex flex-col gap-3 rounded-xl border border-black/[0.06] bg-app-elevated px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-black">{d.type}</p>
                    <p className="text-xs text-app-muted">
                      {d.room}
                      {d.imageIndex != null ? ` · photo ${d.imageIndex + 1}` : ''}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 sm:gap-3">
                    {d.score != null && (
                      <span className="text-xs text-app-muted">{(d.score * 100).toFixed(0)}% confidence</span>
                    )}
                    <Badge variant={severityVariant[d.severity]}>{d.severity}</Badge>
                  </div>
                </div>
              ))}
            </div>
          </Card>
          )}

          {dealReady && (
          <Card>
            <h2 className="font-medium text-black">Financial Breakdown</h2>
            <div className="mt-4 space-y-3 text-sm">
              {[
                { label: 'List / Asking Price', value: formatCurrency(property.listPrice) },
                { label: 'Estimated Rehab', value: formatCurrency(property.rehabCost) },
                { label: 'Total Investment', value: formatCurrency(totalCost), bold: true },
                { label: 'After Repair Value (ARV)', value: formatCurrency(property.arv) },
                { label: 'Gross Margin', value: formatCurrency(margin), green: true },
                {
                  label:
                    (property.rentComps?.length ?? 0) > 0
                      ? `Monthly Rent (avg. of ${property.rentComps!.length} comp(s))`
                      : 'Monthly Rent (est.)',
                  value: `${formatCurrency(property.monthlyRent)}/mo`,
                },
              ].map(({ label, value, bold, green }) => (
                <div key={label} className="flex justify-between border-b border-black/[0.06] pb-2 last:border-0">
                  <span className="text-app-muted">{label}</span>
                  <span className={`${bold ? 'font-semibold' : ''} ${green ? 'text-emerald-600' : 'text-black'}`}>
                    {value}
                  </span>
                </div>
              ))}
            </div>
            {val.asIsSource && (
              <p className="mt-3 text-xs text-app-muted">
                ARV = current value {money(val.asIsValue)} ({val.asIsSource}) + {money(val.repairsValue)} of repairs.
                Rent from {val.rentSource}.
              </p>
            )}
          </Card>
          )}

          {dealReady && (property.rehabItems?.length ?? 0) > 0 && (
            <Card>
              <h2 className="font-medium text-black">Rehab Estimate</h2>
              {val.rehabNote && <p className="mt-1 text-sm text-amber-700">{val.rehabNote}</p>}
              <div className="mt-4 space-y-2 text-sm">
                {property.rehabItems!.map((it) => (
                  <div key={it.label} className="flex justify-between gap-4 border-b border-black/[0.06] pb-2">
                    <div className="min-w-0">
                      <p className="text-black">{it.label}</p>
                      <p className="text-xs text-app-muted">{it.detail}</p>
                    </div>
                    <span className="shrink-0 text-black">{formatCurrency(it.cost)}</span>
                  </div>
                ))}
                <div className="mt-3 space-y-2 border-t border-black/[0.06] pt-3">
                  <div className="flex justify-between font-semibold text-black">
                    <span>Spot repairs (used in deal)</span>
                    <span>{formatCurrency(val.localizedRehabCost ?? property.rehabCost)}</span>
                  </div>
                  {(val.wholeHouseCosmeticCost ?? 0) > 0 && (
                    <div className="flex justify-between text-sm text-app-subtle">
                      <span>Full-house cosmetic refresh</span>
                      <span>{formatCurrency(val.wholeHouseCosmeticCost!)}</span>
                    </div>
                  )}
                  {(val.fullRefreshRehabCost ?? 0) > (val.localizedRehabCost ?? property.rehabCost) && (
                    <div className="flex justify-between font-semibold text-emerald-700">
                      <span>Full refresh (spot + whole cosmetic)</span>
                      <span>{formatCurrency(val.fullRefreshRehabCost!)}</span>
                    </div>
                  )}
                </div>
              </div>
            </Card>
          )}

          <Card>
            <h2 className="font-medium text-black">Comparable Properties</h2>
            <p className="mt-1 text-sm text-app-muted">
              {property.comps.length > 0
                ? dealReady
                  ? 'Recent sales from RentCast with similar size (±100 sqft)'
                  : 'Recent sales from RentCast for this address and size (±100 sqft). Condition not verified — values may change after photo inspection.'
                : 'No comparable sales available for this address (RentCast data missing or no close matches).'}
            </p>
            {property.comps.length > 0 && <div className="table-scroll">
              <table className="mt-4 w-full min-w-[640px] text-sm">
                <thead>
                  <tr className="border-b border-black/[0.06] text-left text-app-muted">
                    <th className="pb-3 font-medium">Address</th>
                    <th className="pb-3 font-medium">Sale Price</th>
                    <th className="pb-3 font-medium">Sqft</th>
                    <th className="pb-3 font-medium">$/sqft</th>
                    <th className="pb-3 font-medium">Distance</th>
                    <th className="pb-3 font-medium">Sold</th>
                  </tr>
                </thead>
                <tbody>
                  {property.comps.map((c) => (
                    <tr key={c.id} className="border-b border-black/[0.06]/50">
                      <td className="py-3 text-black">{c.address}</td>
                      <td className="py-3">{formatCurrency(c.salePrice)}</td>
                      <td className="py-3">{c.sqft.toLocaleString()}</td>
                      <td className="py-3">${Math.round(c.salePrice / c.sqft)}</td>
                      <td className="py-3">{c.distance} mi</td>
                      <td className="py-3 text-app-muted">{c.soldDate}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>}
          </Card>

          <Card>
            <h2 className="font-medium text-black">Rental Comparables</h2>
            <p className="mt-1 text-sm text-app-muted">
              {(property.rentComps?.length ?? 0) > 0 ? (
                dealReady ? (
                  <>
                    Long-term rental listings from RentCast near this property (±100 sqft when available). Deal rent{' '}
                    <span className="font-medium text-black">{formatCurrency(property.monthlyRent)}/mo</span> is the
                    simple average of the comps below.
                  </>
                ) : (
                  'Rental listings from RentCast near this address (±100 sqft when available). Shown for market context only — not used in deal math until photos are assessed.'
                )
              ) : (
                'No rental comps for this address yet. Re-run analysis with RentCast configured, or data was unavailable.'
              )}
            </p>
            {(property.rentComps?.length ?? 0) > 0 && (
              <div className="table-scroll">
                <table className="mt-4 w-full min-w-[640px] text-sm">
                  <thead>
                    <tr className="border-b border-black/[0.06] text-left text-app-muted">
                      <th className="pb-3 font-medium">Address</th>
                      <th className="pb-3 font-medium">Rent / mo</th>
                      <th className="pb-3 font-medium">Sqft</th>
                      <th className="pb-3 font-medium">$/sqft/mo</th>
                      <th className="pb-3 font-medium">Beds/Baths</th>
                      <th className="pb-3 font-medium">Distance</th>
                      <th className="pb-3 font-medium">Listed</th>
                      <th className="pb-3 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {property.rentComps!.map((c) => (
                      <tr key={c.id} className="border-b border-black/[0.06]/50">
                        <td className="py-3 text-black">{c.address}</td>
                        <td className="py-3 font-medium">{formatCurrency(c.rentPrice)}</td>
                        <td className="py-3">{c.sqft ? c.sqft.toLocaleString() : '—'}</td>
                        <td className="py-3">
                          {c.sqft ? `$${(c.rentPrice / c.sqft).toFixed(2)}` : '—'}
                        </td>
                        <td className="py-3 text-app-muted">
                          {c.beds != null ? `${c.beds}/${c.baths ?? '—'}` : '—'}
                        </td>
                        <td className="py-3">{c.distance} mi</td>
                        <td className="py-3 text-app-muted">{c.listedDate}</td>
                        <td className="py-3 text-app-muted">{c.status ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                  {dealReady && (
                    <tfoot>
                      <tr className="border-t border-black/[0.08] font-semibold text-black">
                        <td className="pt-3" colSpan={1}>
                          Average (used in deal)
                        </td>
                        <td className="pt-3">{formatCurrency(property.monthlyRent)}</td>
                        <td className="pt-3" colSpan={6} />
                      </tr>
                    </tfoot>
                  )}
                </table>
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          {dealReady && (
          <Card>
            <h2 className="flex items-center gap-2 font-medium text-black">
              <Target className="h-4 w-4" />
              Recommended Strategy
            </h2>
            <p className="mt-3 text-lg font-medium text-black">
              {strategyLabels[property.strategy as keyof typeof strategyLabels] ?? property.strategy}
            </p>
            <p className="mt-2 text-sm text-app-muted">
              Based on ROI ({formatPercent(property.roi)}), profit of {formatCurrency(property.profit)},{' '}
              {nb.appreciation != null ? `${formatPercent(nb.appreciation)} area appreciation, ` : ''}and estimated rent of{' '}
              {formatCurrency(property.monthlyRent)}/mo.
            </p>
            <div className="mt-4 rounded-xl bg-app-elevated px-4 py-3">
              <p className="text-xs text-app-muted">Rank Score</p>
              <p className="text-2xl font-semibold text-black">
                {property.rankScore}
                <span className="text-sm text-app-muted">/100</span>
              </p>
            </div>
          </Card>
          )}

          <Card>
            <h2 className="flex items-center gap-2 font-medium text-black">
              <Home className="h-4 w-4" />
              Neighborhood Analysis
            </h2>
            <div className="mt-4 space-y-3 text-sm">
              {[
                { key: 'medianPrice', label: 'Median Price', value: money(nb.medianPrice) },
                { key: 'medianRent', label: 'Median Rent', value: money(nb.medianRent, '/mo') },
                {
                  key: 'appreciation',
                  label: 'YoY Appreciation',
                  value: nb.appreciation == null ? 'n/a' : formatPercent(nb.appreciation),
                  green: nb.appreciation != null && nb.appreciation > 0,
                },
                { key: 'schoolRating', label: 'School Rating', value: nb.schoolRating == null ? 'n/a' : `${nb.schoolRating}/10` },
                {
                  key: 'crimeIndex',
                  label: 'Crime Index',
                  value: nb.crimeIndex == null ? 'n/a' : String(nb.crimeIndex),
                  warn: (nb.crimeIndex ?? 0) > 30,
                },
              ].map(({ key, label, value, green, warn }) => (
                <div key={label} className="flex justify-between gap-3">
                  <span className="text-app-muted">
                    {label}
                    {nbSrc[key] && <span className="block text-[11px] text-app-muted/80">{nbSrc[key]}</span>}
                  </span>
                  <span className={`${green ? 'text-emerald-600' : warn ? 'text-amber-500' : 'text-black'}`}>
                    {value}
                  </span>
                </div>
              ))}
            </div>
          </Card>

          <Card padding="sm">
            <h2 className="text-sm font-medium text-black">Analysis Timeline</h2>
            <div className="mt-3 space-y-2 text-xs text-app-muted">
              {(property.analysisLog && property.analysisLog.length > 0
                ? property.analysisLog
                : [
                    '✓ Property data saved',
                    '✓ CV damage scan complete',
                    '✓ ML estimates generated',
                    '✓ Deal metrics calculated',
                    '✓ Report ready',
                  ]
              ).map((line) => (
                <p key={line}>{line}</p>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}
