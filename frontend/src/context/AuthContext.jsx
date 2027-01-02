import { createContext, useContext, useState, useEffect, useCallback } from 'react'
import toast from 'react-hot-toast'
import API, { setCsrfTokens } from '../api/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const loadUser = useCallback(async () => {
    try {
      const csrf = await API.get('/auth/csrf')
      setCsrfTokens(csrf.data)
      const res = await API.get('/auth/me')
      setUser(res.data)
    } catch {
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadUser() }, [loadUser])

  const login = async (email, password) => {
    const res = await API.post('/auth/login', { email, password })
    setCsrfTokens(res.data)
    setUser(res.data.user)
    return res.data
  }

  const register = async (username, email, password) => {
    // Signup now creates an unverified account and deliberately does not start a session.
    const res = await API.post('/auth/signup', { username, email, password })
    return res.data
  }

  const logout = async () => {
    try {
      await API.post('/auth/logout', {})
    } catch {
      // Clear the local UI even if the API is unavailable. Server-side token
      // revocation remains authoritative when the logout request reaches it.
    }
    setCsrfTokens({})
    setUser(null)
    toast.success('Logged out successfully')
  }

  const updateUser = data => setUser(current => current ? { ...current, ...data } : data)

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, updateUser, loadUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be inside AuthProvider')
  return context
}
