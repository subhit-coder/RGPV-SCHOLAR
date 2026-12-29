import { Search, X } from 'lucide-react'
import { type ComponentProps, type ReactNode, useId, useLayoutEffect, useRef } from 'react'

export function Button({
  tone = 'primary',
  className = '',
  ...props
}: ComponentProps<'button'> & {
  tone?: 'primary' | 'secondary' | 'icon'
}) {
  return <button type="button" className={`button ${tone} ${className}`} {...props} />
}

export function Modal({
  title,
  closeLabel,
  onDismiss,
  children,
}: {
  title: string
  closeLabel: string
  onDismiss: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const heading = useId()
  useLayoutEffect(() => {
    const node = ref.current
    node?.showModal()
    return () => node?.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-labelledby={heading}
      onCancel={onDismiss}
      onPointerDown={(event) => {
        if (event.target !== event.currentTarget) return
        const b = event.currentTarget.getBoundingClientRect()
        if (
          event.clientX < b.left ||
          event.clientX > b.right ||
          event.clientY < b.top ||
          event.clientY > b.bottom
        )
          onDismiss()
      }}
    >
      <div className="flex items-center justify-between gap-3">
        <h2 id={heading} className="dialog-title">
          {title}
        </h2>
        <Button tone="icon" aria-label={closeLabel} onClick={onDismiss}>
          <X size={21} />
        </Button>
      </div>
      {children}
    </dialog>
  )
}

export function SearchField({
  label,
  value,
  onChange,
}: {
  label: string
  value: string
  onChange: (value: string) => void
}) {
  return (
    <label className="search-field flex items-center gap-3">
      <span className="sr-only">{label}</span>
      <Search aria-hidden="true" size={20} />
      <input
        type="search"
        className="min-w-0 flex-1"
        maxLength={80}
        placeholder={label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  )
}

export function Notice({
  title,
  children,
  tone = 'neutral',
}: {
  title: string
  children?: ReactNode
  tone?: 'neutral' | 'error' | 'success'
}) {
  return (
    <div className={`notice ${tone}`}>
      <p role="status">{title}</p>
      {children}
    </div>
  )
}

export function Skeleton({ label }: { label: string }) {
  return (
    <div role="status" className="skeleton">
      <span className="sr-only">{label}</span>
    </div>
  )
}
