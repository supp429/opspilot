import { ArrowLeft, Maximize2 } from 'lucide-react'
import { Drawer } from '../../components/Drawer.jsx'
import { api } from '../../services/api.js'
import { useResource } from '../../services/useResource.js'
import { Assistant } from '../assistant/Assistant.jsx'
import { RecordDetails } from './RecordDetails.jsx'
import { recordKind, recordId } from './queue.js'

const loadChanges = signal => api.changes('all', signal)

function ChangeDetails({ change, ...actions }) {
  const { data, error, retry } = useResource(loadChanges)
  if (error) return <p role="alert">{error} <button onClick={retry}>Retry</button></p>
  if (!data) return <p role="status">Checking current changes…</p>
  const row = data.find(r => r.change_id === change.id && r.cluster_id === change.cluster)
  return row ? <RecordDetails row={row} {...actions}/> :
    <p role="status">{change.id} is no longer available on {change.cluster}.</p>
}

export function RecordPanel({ panel, setPanel, assistant, onExpand, ...actions }) {
  const { row, chatting, change } = panel
  const title = chatting ? 'Ask OpsPilot' : change ? 'Change details' : recordKind(row) + ' details'
  const controls = chatting && <>
    {row && <button className="text-action" onClick={() => setPanel({ row })}><ArrowLeft size={14}/> {recordId(row)}</button>}
    <button className="icon-btn" aria-label="Open full chat" title="Open full chat" onClick={onExpand}><Maximize2/></button>
  </>
  return <Drawer title={title} actions={controls} onClose={() => setPanel(null)}>
    {chatting ? <Assistant {...assistant} key={assistant.chat.id}/> :
      change ? <ChangeDetails change={change} {...actions}/> : <RecordDetails row={row} {...actions}/>}
  </Drawer>
}
