import { useEffect, useState } from 'react'

export function getPathname(): string {
  if (typeof window === 'undefined') return '/'
  return window.location.pathname || '/'
}

export function navigate(to: string, replace = false): void {
  if (typeof window === 'undefined') return
  if (window.location.pathname === to) return
  if (replace) {
    window.history.replaceState({}, '', to)
  } else {
    window.history.pushState({}, '', to)
  }
  window.dispatchEvent(new PopStateEvent('popstate'))
}

export function usePathname(): string {
  const [pathname, setPathname] = useState<string>(() => getPathname())

  useEffect(() => {
    const onPop = () => setPathname(getPathname())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  return pathname
}
