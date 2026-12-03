import { useCallback, useEffect, useState } from 'react'
import { Card } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { StatusBadge } from '../components/ui/Badge'
import { Input, Select } from '../components/ui/Input'
import { Search, UserPlus, Shield, Trash2, KeyRound, Link2 } from 'lucide-react'
import { api, type ApiUser } from '../lib/api'
import { PASSWORD_HINT, isPasswordStrong } from '../lib/passwordPolicy'

const ROLES = [
  { value: 'investor', label: 'Investor' },
  { value: 'agent', label: 'Agent' },
  { value: 'admin', label: 'Admin' },
  { value: 'lender', label: 'Lender' },
]

export function AdminUsersPage() {
  const [users, setUsers] = useState<ApiUser[]>([])
  const [query, setQuery] = useState('')
  const [role, setRole] = useState('all')
  const [status, setStatus] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showAdd, setShowAdd] = useState(false)
  const [addForm, setAddForm] = useState({
    name: '',
    email: '',
    password: '',
    role: 'investor',
    status: 'Active',
  })
  const [actionMsg, setActionMsg] = useState('')

  const load = useCallback(() => {
    setLoading(true)
    api
      .adminUsers({ q: query.trim() || undefined, role, status })
      .then(setUsers)
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load users'))
      .finally(() => setLoading(false))
  }, [query, role, status])

  useEffect(() => {
    const t = setTimeout(load, 250)
    return () => clearTimeout(t)
  }, [load])

  const addUser = async () => {
    setError('')
    try {
      await api.adminCreateUser(addForm)
      setShowAdd(false)
      setAddForm({ name: '', email: '', password: '', role: 'investor', status: 'Active' })
      load()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not create user')
    }
  }

  const toggleStatus = async (u: ApiUser) => {
    const next = u.status === 'Active' ? 'Inactive' : 'Active'
    try {
      await api.adminUpdateUser(u.id, { status: next })
      load()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Update failed')
    }
  }

  const deleteUser = async (u: ApiUser) => {
    if (!confirm(`Delete ${u.email}? This cannot be undone.`)) return
    try {
      await api.adminDeleteUser(u.id)
      load()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Delete failed')
    }
  }

  const resetPassword = async (u: ApiUser, mode: 'temp' | 'link') => {
    setActionMsg('')
    try {
      const res = await api.adminResetUserPassword(
        u.id,
        mode === 'link' ? { issueResetLink: true } : {},
      )
      if (res.mode === 'password' && res.temporaryPassword) {
        setActionMsg(`Temporary password for ${u.email}: ${res.temporaryPassword}`)
      } else if (res.resetPath) {
        const full = `${window.location.origin}${res.resetPath}`
        setActionMsg(`Reset link for ${u.email} (2h): ${full}`)
        try {
          await navigator.clipboard.writeText(full)
        } catch {
          /* ignore */
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Reset failed')
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-black">User Management</h1>
          <p className="mt-1 text-sm text-app-muted">
            {users.length} shown · Add, deactivate, delete, reset passwords
          </p>
        </div>
        <Button variant="primary" onClick={() => setShowAdd(true)}>
          <UserPlus className="h-4 w-4" />
          Add User
        </Button>
      </div>

      <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
        <Shield className="mt-0.5 h-4 w-4 shrink-0" />
        Admins can manage all accounts. Users can also request a reset from the login page.
      </div>

      {error && (
        <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>
      )}
      {actionMsg && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900 break-all">
          {actionMsg}
        </div>
      )}

      <div className="flex flex-col gap-3 lg:flex-row lg:flex-wrap">
        <div className="relative min-w-[240px] flex-1">
          <Search className="absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-app-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search name or email…"
            className="w-full rounded-xl border border-black/10 bg-app-surface py-3 pl-11 pr-4 text-sm text-black outline-none focus:border-black/20"
          />
        </div>
        <Select
          label="Role"
          value={role}
          onChange={(e) => setRole(e.target.value)}
          options={[{ value: 'all', label: 'All roles' }, ...ROLES]}
        />
        <Select
          label="Status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          options={[
            { value: 'all', label: 'All statuses' },
            { value: 'Active', label: 'Active' },
            { value: 'Inactive', label: 'Inactive' },
          ]}
        />
      </div>

      {showAdd && (
        <Card>
          <h2 className="font-medium text-black">New user</h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <Input label="Name" value={addForm.name} onChange={(e) => setAddForm((f) => ({ ...f, name: e.target.value }))} />
            <Input
              label="Email"
              type="email"
              value={addForm.email}
              onChange={(e) => setAddForm((f) => ({ ...f, email: e.target.value }))}
            />
            <Input
              label="Password"
              type="password"
              value={addForm.password}
              onChange={(e) => setAddForm((f) => ({ ...f, password: e.target.value }))}
            />
            <p className="text-xs text-app-muted">{PASSWORD_HINT}</p>
            <Select
              label="Role"
              value={addForm.role}
              onChange={(e) => setAddForm((f) => ({ ...f, role: e.target.value }))}
              options={ROLES}
            />
            <Select
              label="Status"
              value={addForm.status}
              onChange={(e) => setAddForm((f) => ({ ...f, status: e.target.value }))}
              options={[
                { value: 'Active', label: 'Active' },
                { value: 'Inactive', label: 'Inactive' },
              ]}
            />
          </div>
          <div className="mt-4 flex gap-2">
            <Button
              variant="primary"
              onClick={addUser}
              disabled={!addForm.name || !addForm.email || !isPasswordStrong(addForm.password)}
            >
              Create user
            </Button>
            <Button variant="ghost" onClick={() => setShowAdd(false)}>
              Cancel
            </Button>
          </div>
        </Card>
      )}

      <Card className="table-scroll p-0">
        {loading ? (
          <p className="p-6 text-sm text-app-muted">Loading users…</p>
        ) : users.length === 0 ? (
          <p className="p-6 text-sm text-app-muted">No users match your filters.</p>
        ) : (
          <table className="w-full min-w-[900px] text-sm">
            <thead>
              <tr className="border-b border-black/[0.06] bg-app-elevated text-left text-app-muted">
                <th className="p-4 font-medium">Name</th>
                <th className="p-4 font-medium">Email</th>
                <th className="p-4 font-medium">Role</th>
                <th className="p-4 font-medium">Status</th>
                <th className="p-4 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b border-black/[0.06]/50">
                  <td className="p-4 font-medium text-black">{u.name}</td>
                  <td className="p-4 text-app-muted">{u.email}</td>
                  <td className="p-4 capitalize text-black">{u.role}</td>
                  <td className="p-4">
                    <StatusBadge status={u.status === 'Active' ? 'Active' : 'Inactive'} />
                  </td>
                  <td className="p-4">
                    <div className="flex flex-wrap gap-2">
                      <Button variant="secondary" size="sm" onClick={() => toggleStatus(u)}>
                        {u.status === 'Active' ? 'Deactivate' : 'Activate'}
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => resetPassword(u, 'temp')} title="Set random password">
                        <KeyRound className="h-3.5 w-3.5" />
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => resetPassword(u, 'link')} title="Reset link">
                        <Link2 className="h-3.5 w-3.5" />
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => deleteUser(u)}>
                        <Trash2 className="h-3.5 w-3.5 text-red-600" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  )
}