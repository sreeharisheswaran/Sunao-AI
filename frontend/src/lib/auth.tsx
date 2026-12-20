import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { apiRequest, clearTokens, getAccessToken, setTokens } from './api'
import type { AIStatus, AuthResponse, UserSummary } from '../types'

interface AuthContextValue {
  user: UserSummary | null
  organizationName: string
  isDemo: boolean
  aiStatus: AIStatus | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  enterDemo: (role: 'manager' | 'field_executive' | 'admin') => Promise<void>
  resetDemo: () => Promise<void>
  register: (payload: {
    organization_name: string
    industry: string
    full_name: string
    email: string
    password: string
    phone?: string
    preferred_language: 'english' | 'hindi' | 'hinglish'
  }) => Promise<void>
  logout: () => void
  refreshAIStatus: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserSummary | null>(null)
  const [organizationName, setOrganizationName] = useState('')
  const [isDemo, setIsDemo] = useState(false)
  const [aiStatus, setAiStatus] = useState<AIStatus | null>(null)
  const [loading, setLoading] = useState(true)

  const refreshAIStatus = useCallback(async () => {
    try {
      const status = await apiRequest<AIStatus>('/system/ai-status', { skipAuth: true })
      setAiStatus(status)
    } catch {
      // ignore if backend temporarily unreachable
    }
  }, [])

  useEffect(() => {
    let active = true
    async function init() {
      await refreshAIStatus()
      if (!getAccessToken()) {
        if (active) setLoading(false)
        return
      }
      try {
        const me = await apiRequest<{
          user: UserSummary
          organization_name: string
          is_demo?: boolean
        }>('/auth/me')
        if (active) {
          setUser(me.user)
          setOrganizationName(me.organization_name)
          setIsDemo(Boolean(me.is_demo))
        }
      } catch {
        clearTokens()
        if (active) {
          setUser(null)
          setOrganizationName('')
          setIsDemo(false)
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    void init()
    return () => {
      active = false
    }
  }, [refreshAIStatus])

  const login = useCallback(async (email: string, password: string) => {
    const res = await apiRequest<AuthResponse>('/auth/login', {
      method: 'POST',
      body: { email, password },
      skipAuth: true,
    })
    setTokens(res.access_token, res.refresh_token)
    setUser(res.user)
    setOrganizationName(res.organization_name)
    setIsDemo(Boolean(res.is_demo))
  }, [])

  const enterDemo = useCallback(async (role: 'manager' | 'field_executive' | 'admin') => {
    const res = await apiRequest<AuthResponse>('/demo/enter', {
      method: 'POST',
      body: { role },
      skipAuth: true,
    })
    setTokens(res.access_token, res.refresh_token)
    setUser(res.user)
    setOrganizationName(res.organization_name)
    setIsDemo(true)
  }, [])

  const resetDemo = useCallback(async () => {
    await apiRequest('/demo/reset', { method: 'POST' })
    // Re-enter with current role so refreshed user IDs remain valid!
    const currentRole = (user?.role || 'manager') as 'manager' | 'field_executive' | 'admin'
    await enterDemo(currentRole)
  }, [enterDemo, user?.role])

  const register = useCallback(
    async (payload: {
      organization_name: string
      industry: string
      full_name: string
      email: string
      password: string
      phone?: string
      preferred_language: 'english' | 'hindi' | 'hinglish'
    }) => {
      const res = await apiRequest<AuthResponse>('/auth/register', {
        method: 'POST',
        body: payload,
        skipAuth: true,
      })
      setTokens(res.access_token, res.refresh_token)
      setUser(res.user)
      setOrganizationName(res.organization_name)
      setIsDemo(Boolean(res.is_demo))
    },
    []
  )

  const logout = useCallback(() => {
    clearTokens()
    setUser(null)
    setOrganizationName('')
    setIsDemo(false)
  }, [])

  return (
    <AuthContext.Provider
      value={{
        user,
        organizationName,
        isDemo,
        aiStatus,
        loading,
        login,
        enterDemo,
        resetDemo,
        register,
        logout,
        refreshAIStatus,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
