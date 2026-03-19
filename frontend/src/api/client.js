import axios from 'axios'

const BASE = '/api/v1'

// ── Axios instance ─────────────────────────────────────────────────────────
// Timeout set to 10 minutes — PDF analysis can legitimately take 2–3 minutes
// for large reports. The previous 5-minute limit was causing premature failures.
const api = axios.create({
  baseURL: BASE,
  timeout: 600_000,   // 10 minutes
})

// ── Response interceptor ───────────────────────────────────────────────────
// Normalises ALL error shapes into a single Error object so every caller
// can do a simple try/catch without inspecting the error structure.
api.interceptors.response.use(
  response => response,
  error => {
    // Network error (backend not reachable)
    if (!error.response) {
      return Promise.reject(
        new Error('Cannot reach the backend server. Is FastAPI running on port 8000?')
      )
    }

    // HTTP error from FastAPI
    const detail =
      error.response?.data?.detail ||
      error.response?.data?.message ||
      error.message ||
      `HTTP ${error.response.status} error`

    return Promise.reject(new Error(detail))
  }
)

// ── Health check ──────────────────────────────────────────────────────────
export async function checkHealth() {
  const { data } = await api.get('/health')
  return data
}

// ── Main analysis endpoint ────────────────────────────────────────────────
/**
 * Upload a PDF and run the full ESG fraud detection pipeline.
 *
 * @param {File}     file         - the PDF File object from the browser
 * @param {Function} onProgress   - (percent: number, label: string) => void
 * @returns {Promise<object>}     - full pipeline result dict
 */
export async function analyzePDF(file, onProgress) {
  const form = new FormData()
  form.append('file', file)

  const { data } = await api.post('/analyze', form, {
    headers: { 'Content-Type': 'multipart/form-data' },

    // Track real upload progress (covers 0–30%)
    onUploadProgress: (event) => {
      if (event.total && event.total > 0) {
        const uploadPct = Math.round((event.loaded / event.total) * 30)
        onProgress?.(uploadPct, 'Uploading PDF…')
      }
    },
  })

  // Validate the response shape before returning it
  // This catches cases where FastAPI returns 200 but with an unexpected body
  if (!data) {
    throw new Error('Backend returned an empty response')
  }
  if (data.success === false) {
    throw new Error(data.message || 'Pipeline returned a failure status')
  }

  // The actual pipeline output lives inside data.data when using APIResponse
  // Return it directly so Dashboard.jsx receives the pipeline dict
  return data.data ?? data
}

export default api