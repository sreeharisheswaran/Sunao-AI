/**
 * Tenant- and user-scoped IndexedDB queue for offline field-visit recordings.
 *
 * Guarantees:
 * - Zero third-party dependencies.
 * - Strictly scoped by (organizationId, userId) so logout/account switching never leaks audio.
 * - Records are removed from IndexedDB ONLY after server upload acknowledgement (HTTP 2xx).
 * - Deduplicates sync attempts using a client-generated idempotency key per recording.
 */

const DB_NAME = 'sunao_offline_queue_v1'
const DB_VERSION = 1
const STORE_NAME = 'queued_recordings'

export type OfflineQueueStatus = 'pending_upload' | 'uploading' | 'failed'

export interface QueuedRecordingRecord {
  id: string
  clientRequestId: string
  clientUploadId: string
  organizationId: string
  userId: string
  customerId: string | null
  visitDate: string
  visitCategory: string
  locationText: string | null
  languageHint: string
  filename: string
  mimeType: string
  durationSeconds: number
  recordingStartedAt?: string | null
  recordingCompletedAt?: string | null
  source: 'voice_note' | 'audio_upload'
  blob: Blob
  status: OfflineQueueStatus
  attempts: number
  lastError: string | null
  createdAt: string
}

function openQueueDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB is unavailable in this browser.'))
      return
    }
    const req = indexedDB.open(DB_NAME, DB_VERSION)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        const store = db.createObjectStore(STORE_NAME, { keyPath: 'id' })
        store.createIndex('by_owner', ['organizationId', 'userId'], { unique: false })
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error || new Error('Failed to open offline queue database.'))
  })
}

export async function enqueueOfflineRecording(
  item: Omit<
    QueuedRecordingRecord,
    'id' | 'clientRequestId' | 'clientUploadId' | 'status' | 'attempts' | 'lastError' | 'createdAt'
  > & { clientRequestId?: string; clientUploadId?: string }
): Promise<QueuedRecordingRecord> {
  const genId = (prefix: string) =>
    crypto.randomUUID ? `${prefix}_${crypto.randomUUID()}` : `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2)}`
  const record: QueuedRecordingRecord = {
    ...item,
    id: genId('rec'),
    clientRequestId: item.clientRequestId || genId('visit'),
    clientUploadId: item.clientUploadId || genId('audio'),
    status: 'pending_upload',
    attempts: 0,
    lastError: null,
    createdAt: new Date().toISOString(),
  }
  const db = await openQueueDb()
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite')
    tx.objectStore(STORE_NAME).put(record)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error || new Error('Failed to save offline recording.'))
  })
  db.close()
  return record
}

export async function listOfflineRecordings(
  organizationId: string,
  userId: string
): Promise<QueuedRecordingRecord[]> {
  try {
    const db = await openQueueDb()
    const rows = await new Promise<QueuedRecordingRecord[]>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readonly')
      const idx = tx.objectStore(STORE_NAME).index('by_owner')
      const req = idx.getAll([organizationId, userId])
      req.onsuccess = () => resolve((req.result || []) as QueuedRecordingRecord[])
      req.onerror = () => reject(req.error || new Error('Failed to read offline queue.'))
    })
    db.close()
    return rows.sort((a, b) => b.createdAt.localeCompare(a.createdAt))
  } catch {
    return []
  }
}

export async function recoverInterruptedUploads(
  organizationId: string,
  userId: string
): Promise<void> {
  const items = await listOfflineRecordings(organizationId, userId)
  for (const item of items) {
    if (item.status === 'uploading') {
      await updateOfflineRecording(item.id, {
        status: 'pending_upload',
        lastError: 'Previous upload was interrupted — ready to retry safely.',
      })
    }
  }
}

export async function updateOfflineRecording(
  id: string,
  patch: Partial<Pick<QueuedRecordingRecord, 'status' | 'attempts' | 'lastError'>>
): Promise<void> {
  const db = await openQueueDb()
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite')
    const store = tx.objectStore(STORE_NAME)
    const getReq = store.get(id)
    getReq.onsuccess = () => {
      const existing = getReq.result as QueuedRecordingRecord | undefined
      if (existing) {
        store.put({ ...existing, ...patch })
      }
    }
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error || new Error('Failed to update offline recording.'))
  })
  db.close()
}

export async function removeOfflineRecording(id: string): Promise<void> {
  const db = await openQueueDb()
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite')
    tx.objectStore(STORE_NAME).delete(id)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error || new Error('Failed to remove offline recording.'))
  })
  db.close()
}
