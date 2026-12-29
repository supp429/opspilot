import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'

export function Drawer({ title, onClose, children, actions }) {
  const ref = useRef(null)
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return <dialog ref={ref} aria-label={title} className="work-drawer" onCancel={e => {
    if (e.target === ref.current) { e.preventDefault(); onClose() }
  }} onClick={e => { if (e.target === ref.current && e.clientX < ref.current.getBoundingClientRect().left) onClose() }}>
    <header><h2>{title}</h2>{actions}<button className="icon-btn" aria-label="Close panel" onClick={onClose}><X/></button></header>
    {children}
  </dialog>
}
