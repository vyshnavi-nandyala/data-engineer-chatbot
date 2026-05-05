import axios from 'axios'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

export interface SourceDocument {
  title: string
  content: string
  relevance_score: number
  source: string
}

export interface ToolResult {
  tool_name: string
  success: boolean
  result: Record<string, unknown>
  error?: string
}

export interface StreamChunk {
  type: 'token' | 'sources' | 'tool_result' | 'done' | 'error'
  content?: string
  sources?: SourceDocument[]
  tool_results?: ToolResult[]
  error?: string
}

export interface ChatHistoryMessage {
  role: 'user' | 'assistant'
  content: string
  timestamp?: string
}

export interface ChatHistoryResponse {
  session_id: string
  messages: ChatHistoryMessage[]
  message_count: number
}

/**
 * Stream a chat message and call handlers for each chunk type.
 * Uses fetch + ReadableStream for true SSE-style streaming.
 */
export async function streamChat(
  message: string,
  sessionId: string,
  handlers: {
    onToken: (text: string) => void
    onSources: (sources: SourceDocument[]) => void
    onToolResult: (results: ToolResult[]) => void
    onDone: () => void
    onError: (error: string) => void
  },
): Promise<void> {
  const response = await fetch(`${API_URL}/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, session_id: sessionId, stream: true }),
  })

  if (!response.ok) {
    handlers.onError(`HTTP ${response.status}: ${response.statusText}`)
    return
  }

  const reader = response.body?.getReader()
  if (!reader) {
    handlers.onError('No response body')
    return
  }

  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() ?? ''

    for (const line of lines) {
      const trimmed = line.trim()
      if (!trimmed) continue
      try {
        const chunk: StreamChunk = JSON.parse(trimmed)
        switch (chunk.type) {
          case 'token':
            if (chunk.content) handlers.onToken(chunk.content)
            break
          case 'sources':
            if (chunk.sources) handlers.onSources(chunk.sources)
            break
          case 'tool_result':
            if (chunk.tool_results) handlers.onToolResult(chunk.tool_results)
            break
          case 'done':
            handlers.onDone()
            break
          case 'error':
            handlers.onError(chunk.error ?? 'Unknown error')
            break
        }
      } catch {
        // Ignore malformed lines
      }
    }
  }
}

export async function getChatHistory(sessionId: string): Promise<ChatHistoryResponse> {
  const { data } = await axios.get<ChatHistoryResponse>(`${API_URL}/api/chat/history`, {
    params: { session_id: sessionId },
  })
  return data
}

export async function clearChatHistory(sessionId: string): Promise<void> {
  await axios.delete(`${API_URL}/api/chat/history`, {
    params: { session_id: sessionId },
  })
}

export async function checkHealth(): Promise<boolean> {
  try {
    await axios.get(`${API_URL}/health`, { timeout: 5000 })
    return true
  } catch {
    return false
  }
}
