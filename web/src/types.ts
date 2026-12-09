// Types that mirror app/schemas. Keep them in step with the back-end.

export interface SearchHit {
  level: string
  number: string
  title: string
  excerpt: string
  score: number
}

export interface Source {
  title: string
  paragraph_or_chapter: string | null
  accession_number: string | null
  url: string | null
}

export interface Keyword {
  text: string
  position: number
}

export interface Topic {
  number: string
  title: string
  guidance: string | null
  preservation: string | null
  deletion_rule: string | null
  filter_titles: string[]
  keywords: Keyword[]
  sources: Source[]
  group: { number: string; title: string }
  main_group: { number: string; title: string }
}

export interface UpdateVersion {
  id: number
  status: string
  publication_date: string | null
  started_at: string
  finished_at: string | null
  topic_count: number | null
  error_message: string | null
}

export interface UpdateStatus {
  running: boolean
  latest_version: UpdateVersion | null
}

export interface UpdateStarted {
  status: string
}

// ---- Step 4: browsing and facets ----

export type KleKind = 'main_group' | 'group' | 'topic' | 'facet'

/** What the detail panel shows. The kind decides which get_* tool is called. */
export interface Selection {
  kind: KleKind
  number: string
}

export interface NamedRef {
  number: string
  title: string
}

export interface MainGroup {
  number: string
  title: string
  guidance: string | null
  filter_titles: string[]
  keywords: Keyword[]
  groups: NamedRef[]
}

export interface Group {
  number: string
  title: string
  guidance: string | null
  filter_titles: string[]
  keywords: Keyword[]
  sources: Source[]
  main_group: NamedRef
  topics: NamedRef[]
}

export interface Facet {
  number: string
  title: string
  guidance: string | null
  preservation: string | null
  keywords: Keyword[]
  category: NamedRef
}

export interface FacetCategory {
  number: string
  title: string
  guidance: string | null
  facets: NamedRef[]
}

// ---- Step 5: suggestions ----

export interface Suggestion {
  number: string
  title: string
  level: string
  score: number
  reasoning: string | null
  preservation: string | null
  deletion_rule: string | null
  sources: Source[]
}

export interface Suggestions {
  suggestions: Suggestion[]
  /** True when the LLM ranked the candidates. False means the lexical ranking was used. */
  reranked: boolean
  source: 'llm' | 'lexical'
}

// ---- Step 6: chat ----

/** Suggestions from a document also carry the approved text of the document. */
export interface DocumentSuggestions extends Suggestions {
  case_text: string
}

/** The case the chat is about: what the user typed or uploaded, and the suggestions shown. */
export interface ChatContext {
  caseText: string
  sourceLabel: string
  suggestions: { number: string; title: string }[]
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  toolCalls?: { name: string; ok: boolean }[]
  kleNumbers?: string[]
}

export interface ChatReply {
  reply: string
  tool_calls: { name: string; ok: boolean }[]
  kle_numbers: string[]
}

// ---- LLM-log ----

export interface LlmCall {
  id: number
  created_at: string
  kind: 'rerank' | 'chat'
  model: string
  duration_ms: number
  status: 'ok' | 'error'
  error_type: string | null
  prompt_tokens: number | null
  completion_tokens: number | null
  total_tokens: number | null
  reasoning_tokens: number | null
  detail: string
}

export interface LlmSummary {
  days: number
  calls: number
  errors: number
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  average_duration_ms: number
}
