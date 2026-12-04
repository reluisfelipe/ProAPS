import type { AnchorHTMLAttributes, ButtonHTMLAttributes } from 'react'
import { Link } from 'react-router-dom'
import type { LinkProps } from 'react-router-dom'
import { Search } from 'lucide-react'

type Variant = 'primary' | 'secondary' | 'demo'
type ControlStyle = { variant?: Variant; className?: string }

function controlClass(variant: Variant, className: string) {
  return ['button', variant === 'secondary' ? '' : variant, className].filter(Boolean).join(' ')
}

export function Button({ variant = 'secondary', className = '', type = 'button', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & ControlStyle) {
  return <button className={controlClass(variant, className)} type={type} {...props} />
}

export function ActionLink({ variant = 'secondary', className = '', ...props }: LinkProps & ControlStyle) {
  return <Link className={controlClass(variant, className)} {...props} />
}

export function DownloadLink({ variant = 'secondary', className = '', ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & ControlStyle) {
  return <a className={controlClass(variant, className)} download {...props} />
}

export function SearchField({ label, placeholder, value, onChange, className }: {
  label: string; placeholder: string; value: string; onChange: (value: string) => void; className?: string
}) {
  return <label className={className}>
    <span>{label}</span>
    <span className="search-field">
      <input type="search" placeholder={placeholder} value={value} onChange={event => onChange(event.target.value)} />
      <span className="search-icon" aria-hidden="true"><Search size={17} /></span>
    </span>
  </label>
}
