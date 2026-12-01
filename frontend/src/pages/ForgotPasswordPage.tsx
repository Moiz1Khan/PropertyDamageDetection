import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../components/ui/Button'
import { Input } from '../components/ui/Input'
import { Card } from '../components/ui/Card'
import { api } from '../lib/api'

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')
  const [resetPath, setResetPath] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    setResetPath(null)
    try {
      const res = await api.passwordResetRequest(email)
      setMessage(res.message)
      setResetPath(res.resetPath)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Request failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-app-bg px-4 py-12">
      <div className="mx-auto w-full max-w-md">
        <h1 className="text-2xl font-semibold text-black">Reset password</h1>
        <p className="mt-2 text-sm text-app-muted">
          Enter your account email. A secure reset link is created (valid 2 hours). Until email delivery is wired, copy the
          link from this screen or ask an admin.
        </p>

        {error && <p className="mt-4 text-sm text-red-600">{error}</p>}

        <form onSubmit={submit} className="mt-6 space-y-4">
          <Input label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <Button type="submit" variant="primary" className="w-full" disabled={loading}>
            {loading ? 'Working…' : 'Get reset link'}
          </Button>
        </form>

        {message && (
          <Card className="mt-6 text-sm text-app-muted">
            <p>{message}</p>
            {resetPath && (
              <p className="mt-3">
                <Link to={resetPath} className="font-medium text-black underline">
                  Open reset page
                </Link>
              </p>
            )}
          </Card>
        )}

        <p className="mt-8 text-center text-sm text-app-muted">
          <Link to="/login" className="text-black hover:underline">
            Back to log in
          </Link>
        </p>
      </div>
    </div>
  )
}