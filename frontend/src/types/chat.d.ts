export interface Message {
  id: string
  role: 'user' | 'assistant' | 'agent' | 'system'
  content: string
  intent?: string
  sentiment?: string
  time: string
}

export interface IntentResult {
  intent_code: string
  intent_name: string
  confidence: number
}
