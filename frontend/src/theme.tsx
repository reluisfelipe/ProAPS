import { createContext, useContext, useEffect, useLayoutEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { Moon, Sun } from 'lucide-react'

type Theme = 'light' | 'dark'

const storageKey = 'proaps:theme'
const systemTheme = window.matchMedia('(prefers-color-scheme: dark)')
const ThemeContext = createContext<{ dark: boolean; toggle: () => void }>({ dark: false, toggle: () => {} })

function readTheme(): Theme | null {
  try {
    const saved = localStorage.getItem(storageKey)
    return saved === 'light' || saved === 'dark' ? saved : null
  } catch {
    return null
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [preference, setPreference] = useState(readTheme)
  const [systemDark, setSystemDark] = useState(systemTheme.matches)
  const dark = preference === null ? systemDark : preference === 'dark'

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  }, [dark])

  useEffect(() => {
    const followSystem = () => setSystemDark(systemTheme.matches)
    const syncPreference = (event: StorageEvent) => {
      if (event.key === storageKey || event.key === null) setPreference(readTheme())
    }
    systemTheme.addEventListener('change', followSystem)
    window.addEventListener('storage', syncPreference)
    followSystem()
    return () => {
      systemTheme.removeEventListener('change', followSystem)
      window.removeEventListener('storage', syncPreference)
    }
  }, [])

  function toggle() {
    const next = dark ? 'light' : 'dark'
    setPreference(next)
    try {
      localStorage.setItem(storageKey, next)
    } catch {
      // The selected theme still applies during this visit.
    }
  }

  return <ThemeContext.Provider value={{ dark, toggle }}>{children}</ThemeContext.Provider>
}

export function ThemeToggle() {
  const { dark, toggle } = useContext(ThemeContext)
  const label = dark ? 'Ativar modo claro' : 'Ativar modo escuro'
  const Icon = dark ? Sun : Moon
  return <button type="button" className="icon-button theme-toggle" aria-label={label} title={label} onClick={toggle}>
    <Icon size={18} aria-hidden="true" />
  </button>
}
