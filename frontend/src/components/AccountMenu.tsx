import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { HelpCircle, LogOut, Settings, User } from 'lucide-react'
import { StatusBadge } from './ui'

export type AccountMenuProps = {
  initials: string
  displayName: string
  businessName?: string
  role: 'Merchant' | 'Consumer' | 'Admin'
  onViewProfile: () => void
  onSettings: () => void
  onHelp: () => void
  onSignOut: () => void
}

export function AccountMenu({
  initials,
  displayName,
  businessName,
  role,
  onViewProfile,
  onSettings,
  onHelp,
  onSignOut,
}: AccountMenuProps) {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement | null>(null)
  const triggerRef = useRef<HTMLButtonElement | null>(null)
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([])

  useEffect(() => {
    if (!open) return
    function onPointerDown(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false)
      }
    }
    function onKeyDown(event: globalThis.KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault()
        setOpen(false)
        triggerRef.current?.focus()
      }
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  function focusItem(index: number) {
    const items = itemRefs.current.filter(Boolean) as HTMLButtonElement[]
    if (!items.length) return
    const next = (index + items.length) % items.length
    items[next]?.focus()
  }

  function handleMenuKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const items = itemRefs.current.filter(Boolean) as HTMLButtonElement[]
    const currentIndex = items.indexOf(document.activeElement as HTMLButtonElement)
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      focusItem(currentIndex < 0 ? 0 : currentIndex + 1)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      focusItem(currentIndex < 0 ? items.length - 1 : currentIndex - 1)
    } else if (event.key === 'Home') {
      event.preventDefault()
      focusItem(0)
    } else if (event.key === 'End') {
      event.preventDefault()
      focusItem(items.length - 1)
    }
  }

  function handleSelect(action: () => void) {
    setOpen(false)
    action()
  }

  const roleTone = role === 'Admin' ? 'info' : role === 'Consumer' ? 'warning' : 'success'

  return (
    <div className="account-menu-wrap" ref={containerRef}>
      <button
        ref={triggerRef}
        type="button"
        className="avatar small account-menu-trigger"
        aria-label="Account menu"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen(v => !v)}
        onKeyDown={e => {
          if (e.key === 'ArrowDown' && !open) {
            e.preventDefault()
            setOpen(true)
            setTimeout(() => focusItem(0), 0)
          }
        }}
      >
        {initials}
      </button>

      {open ? (
        <div
          className="account-menu-dropdown"
          role="menu"
          aria-label="Account actions"
          onKeyDown={handleMenuKeyDown}
        >
          <div className="account-menu-identity">
            <div className="avatar small" aria-hidden="true">
              {initials}
            </div>
            <div className="account-menu-identity-text">
              <strong className="account-menu-name">{displayName}</strong>
              {businessName ? <span className="account-menu-business">{businessName}</span> : null}
              <StatusBadge tone={roleTone}>{role}</StatusBadge>
            </div>
          </div>

          <div className="account-menu-list">
            <button
              ref={el => { itemRefs.current[0] = el }}
              type="button"
              role="menuitem"
              className="account-menu-item"
              onClick={() => handleSelect(onViewProfile)}
            >
              <User size={16} aria-hidden="true" />
              <span>View Profile</span>
            </button>
            <button
              ref={el => { itemRefs.current[1] = el }}
              type="button"
              role="menuitem"
              className="account-menu-item"
              onClick={() => handleSelect(onSettings)}
            >
              <Settings size={16} aria-hidden="true" />
              <span>Settings</span>
            </button>
            <button
              ref={el => { itemRefs.current[2] = el }}
              type="button"
              role="menuitem"
              className="account-menu-item"
              onClick={() => handleSelect(onHelp)}
            >
              <HelpCircle size={16} aria-hidden="true" />
              <span>Help &amp; Support</span>
            </button>

            <div className="account-menu-divider" role="separator" />

            <button
              ref={el => { itemRefs.current[3] = el }}
              type="button"
              role="menuitem"
              className="account-menu-item account-menu-item-danger"
              onClick={() => handleSelect(onSignOut)}
            >
              <LogOut size={16} aria-hidden="true" />
              <span>Sign Out</span>
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
