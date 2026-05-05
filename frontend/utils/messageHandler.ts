import { v4 as uuidv4 } from 'uuid'
import { SourceDocument, ToolResult } from './api'

export type MessageStatus = 'sending' | 'streaming' | 'done' | 'error'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
  status: MessageStatus
  sources?: SourceDocument[]
  toolResults?: ToolResult[]
  isTyping?: boolean
}

export function createUserMessage(content: string): ChatMessage {
  return {
    id: uuidv4(),
    role: 'user',
    content,
    timestamp: new Date(),
    status: 'done',
  }
}

export function createAssistantMessage(partial = ''): ChatMessage {
  return {
    id: uuidv4(),
    role: 'assistant',
    content: partial,
    timestamp: new Date(),
    status: 'streaming',
    isTyping: true,
  }
}

export function formatTimestamp(date: Date): string {
  return date.toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  })
}

export function getSessionId(): string {
  if (typeof window === 'undefined') return 'default'
  let id = sessionStorage.getItem('chat_session_id')
  if (!id) {
    id = uuidv4()
    sessionStorage.setItem('chat_session_id', id)
  }
  return id
}

export const SUGGESTED_PROMPTS = [
  'What is the difference between ETL and ELT?',
  'How do I optimize a slow SQL query in Snowflake?',
  'Explain the Medallion architecture (Bronze-Silver-Gold)',
  'What are dbt best practices for incremental models?',
  'How do I set up an Apache Airflow DAG for daily ETL?',
  'What are the best practices for data quality in pipelines?',
  'Explain Snowflake clustering keys and when to use them',
  'How do I implement CDC (Change Data Capture) with Debezium?',
]
