import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Button } from '../components/ui/Button'
import { Input } from '../components/ui/Input'
import { api } from '../lib/api'
import { PASSWORD_HINT, isPasswordStrong } from '../lib/passwordPolicy'

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const tokenFromUrl = params.get('token') ?? ''
  const [token, setToken] = useState(tokenFromUrl)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (password !== confirm) {
      setError('Passwords do not match')
      return
    }
    setLoading(true)
    setError('')
    try {
      await api.passwordResetConfirm(token, password)
      setDone(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reset failed')
    } finally {
      setLoading(false)
    }
  }

  if (done) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-app-bg px-4">
        <p className="text-lg font-medium text-black">Password updated</p>
        <Link to="/login" className="mt-4 text-sm text-black underline">
          Log in
        </Link>
      </div>
    )
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-app-bg px-4 py-12">
      <div className="mx-auto w-full max-w-md">
        <h1 className="text-2xl font-semibold text-black">Choose new password</h1>
        <form onSubmit={submit} className="mt-6 space-y-4">
          {!tokenFromUrl && (
            <Input label="Reset token" value={token} onChange={(e) => setToken(e.target.value)} required />
          )}
          <Input
            label="New password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={8}
          />
          <p className="-mt-2 text-xs text-app-muted">{PASSWORD_HINT}</p>
          <Input
            label="Confirm password"
            type="password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            required
            minLength={8}
          />
          {error && <p className="text-sm text-red-600">{error}</p>}
          <Button
            type="submit"
            variant="primary"
            className="w-full"
            disabled={loading || !isPasswordStrong(password) || password !== confirm}
          >
            {loading ? 'Saving…' : 'Update password'}
          </Button>
        </form>
        <p className="mt-6 text-center text-sm text-app-muted">
          <Link to="/login" className="text-black hover:underline">
            Back to log in
          </Link>
        </p>
      </div>
    </div>
  )
}