import type {
  CoverageResponse,
  EvidencePayload,
  RecommendationRequest,
  RecommendationResponse,
  ZhejiangAdmissionsResponse
} from './types'

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {})
    },
    ...init
  })
  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `请求失败：${response.status}`)
  }
  return response.json() as Promise<T>
}

export function getHealth(): Promise<{ status: string }> {
  return requestJson('/health')
}

export function getCoverage(): Promise<CoverageResponse> {
  return requestJson('/v1/coverage')
}

export function getRecommendation(payload: RecommendationRequest): Promise<RecommendationResponse> {
  return requestJson('/v1/recommendations', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function getEvidence(candidateId: string): Promise<EvidencePayload> {
  return requestJson(`/v1/evidence/${candidateId}`)
}

export function queryZhejiangAdmissions(params: {
  year?: number
  year_from?: number
  year_to?: number
  school_name?: string
  major_name?: string
  limit?: number
  offset?: number
}): Promise<ZhejiangAdmissionsResponse> {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value))
    }
  })
  return requestJson(`/v1/zhejiang-admissions?${search.toString()}`)
}
