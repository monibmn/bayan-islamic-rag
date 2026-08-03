export type Language = 'fa' | 'ar' | 'ku' | 'en'
export type AnswerMode = 'concise' | 'balanced' | 'detailed'
export type Confidence = 'high' | 'medium' | 'low' | 'none'
export type ReviewStatus = 'pending' | 'reviewed' | 'verified'

export interface User {
  id: number
  username: string
  email: string
  role: 'admin' | 'user'
  preferred_language: Language
  subscription_status: string
  is_active: boolean
  created_at?: string
}

export interface AuthSession {
  id: number
  user_agent?: string
  expires_at: string
  last_used_at?: string
  created_at: string
  current: boolean
}

export interface ApiKeyInfo {
  id: number
  name: string
  key_prefix: string
  is_active: boolean
  created_at?: string
  last_used_at?: string
}

export interface ApiKeyCreated extends ApiKeyInfo {
  api_key: string
}

export interface Citation {
  index: number
  chunk_id: number
  source_id?: number
  book: string
  author?: string
  volume?: string
  page?: string
  chapter?: string
  verse_key?: string
  hadith_number?: string
  excerpt: string
  relevance_score: number
  authority_rank: number
  verified: boolean
}

export interface RetrievalMeta {
  strategy: string
  candidates: number
  evidence_count: number
  model?: string
  latency_ms: number
}

export interface ChatResponse {
  answer: string
  confidence: Confidence
  confidence_score: number
  sources: Citation[]
  limitations: string[]
  conversation_id?: number
  message_id?: number
  language: Language
  cached: boolean
  request_id?: string
  retrieval: RetrievalMeta
}

export interface Conversation {
  id: number
  title?: string
  language: Language
  created_at?: string
  updated_at?: string
}

export interface StoredMessage {
  id: number
  sender: 'user' | 'assistant' | 'system'
  content: string
  language: Language
  confidence?: Confidence
  confidence_score?: number
  metadata?: { sources?: Citation[]; limitations?: string[]; cached?: boolean }
  created_at?: string
}

export interface ConversationDetail extends Conversation {
  messages: StoredMessage[]
}

export interface UiMessage {
  key: string
  role: 'user' | 'assistant'
  content: string
  response?: ChatResponse
  pending?: boolean
  error?: string
}

export interface Source {
  id: number
  title: string
  author?: string
  school?: string
  category: string
  language: Language
  license?: string
  status: 'active' | 'inactive' | 'quarantined'
  edition?: string
  publisher?: string
  publication_year?: string
  review_status: ReviewStatus
  authority_rank: number
  created_at?: string
}

export interface SearchResult {
  chunk_id: number
  source_id: number
  title: string
  author?: string
  category: string
  language: Language
  page_number?: string
  volume?: string
  chapter?: string
  topic?: string
  snippet: string
}

export interface Metrics {
  users: number
  sources: number
  chunks: number
  messages: number
  requests: number
  avg_latency_ms: number
  languages: Record<string, number>
  confidence: Record<string, number>
  cache: Record<string, string | number>
}
