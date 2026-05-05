import React, { useState, useCallback, useRef } from 'react'
import { Trash2, Database, Wifi, WifiOff, Settings, Zap } from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import MessageList from './MessageList'
import InputBox from './InputBox'
import { ChatMessage, createUserMessage, createAssistantMessage, getSessionId } from '@/utils/messageHandler'
import { streamChat, clearChatHistory } from '@/utils/api'
import clsx from 'clsx'

interface StatusBadgeProps {
  online: boolean | null
}

function StatusBadge({ online }: StatusBadgeProps) {
  if (online === null) return null
  return (
    <div className={clsx(
      'flex items-center gap-1.5 text-xs px-2 py-1 rounded-full',
      online
        ? 'bg-green-900/40 text-green-400 border border-green-800'
        : 'bg-red-900/40 text-red-400 border border-red-800',
    )}>
      {online ? <Wifi size={10} /> : <WifiOff size={10} />}
      {online ? 'Backend connected' : 'Backend offline'}
    </div>
  )
}

export default function ChatInterface() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [online, setOnline] = useState<boolean | null>(null)
  const abortRef = useRef<boolean>(false)
  const sessionId = getSessionId()

  const checkBackend = useCallback(async () => {
    try {
      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/health`,
        { signal: AbortSignal.timeout(5000) }
      )
      setOnline(res.ok)
    } catch {
      setOnline(false)
    }
  }, [])

  React.useEffect(() => {
    checkBackend()
    const t = setInterval(checkBackend, 30000)
    return () => clearInterval(t)
  }, [checkBackend])

  const handleSend = useCallback(async () => {
    const text = input.trim()
    if (!text || isLoading) return

    setInput('')
    abortRef.current = false

    const userMsg = createUserMessage(text)
    const assistantMsg = createAssistantMessage()

    setMessages((prev) => [...prev, userMsg, assistantMsg])
    setIsLoading(true)

    await streamChat(text, sessionId, {
      onToken: (token) => {
        if (abortRef.current) return
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsg.id
              ? { ...m, content: m.content + token, isTyping: false }
              : m,
          ),
        )
      },
      onSources: (sources) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantMsg.id ? { ...m, sources } : m)),
        )
      },
      onToolResult: (toolResults) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantMsg.id ? { ...m, toolResults } : m)),
        )
      },
      onDone: () => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsg.id ? { ...m, status: 'done', isTyping: false } : m,
          ),
        )
        setIsLoading(false)
      },
      onError: (error) => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsg.id
              ? {
                  ...m,
                  content: `**Error:** ${error}\n\nPlease ensure the backend is running and your API key is configured.`,
                  status: 'error',
                  isTyping: false,
                }
              : m,
          ),
        )
        setIsLoading(false)
        setOnline(false)
      },
    })
  }, [input, isLoading, sessionId])

  const handleStop = useCallback(() => {
    abortRef.current = true
    setMessages((prev) =>
      prev.map((m, i) =>
        i === prev.length - 1 && m.role === 'assistant'
          ? { ...m, status: 'done', isTyping: false }
          : m,
      ),
    )
    setIsLoading(false)
  }, [])

  const handleClear = useCallback(async () => {
    if (messages.length === 0) return
    if (!window.confirm('Clear conversation history?')) return
    await clearChatHistory(sessionId).catch(() => {})
    setMessages([])
  }, [messages, sessionId])

  const handleSuggestedPrompt = useCallback(
    (prompt: string) => {
      setInput(prompt)
    },
    [],
  )

  return (
    <div className="flex flex-col h-screen bg-surface-900">
      {/* ── Header ── */}
      <header className="flex-shrink-0 border-b border-surface-700 bg-surface-800/80 backdrop-blur-sm">
        <div className="max-w-4xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-brand-500 to-accent-purple flex items-center justify-center shadow-lg">
              <Database size={18} className="text-white" />
            </div>
            <div>
              <h1 className="font-bold text-white text-sm leading-tight gradient-text">
                Data Engineering AI
              </h1>
              <p className="text-xs text-slate-500">RAG + MCP · Powered by Claude</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <StatusBadge online={online} />

            {/* RAG + MCP indicator */}
            <div className="hidden sm:flex items-center gap-1.5 text-xs text-slate-500 border border-surface-600 rounded-full px-2 py-1">
              <Zap size={10} className="text-accent-cyan" />
              RAG enabled
            </div>

            <button
              onClick={handleClear}
              disabled={messages.length === 0}
              className="p-2 rounded-lg text-slate-500 hover:text-red-400 hover:bg-red-900/20 transition-colors disabled:opacity-30 disabled:cursor-not-allowed"
              title="Clear conversation"
            >
              <Trash2 size={16} />
            </button>
          </div>
        </div>
      </header>

      {/* ── Messages ── */}
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-4xl mx-auto h-full">
          <AnimatePresence initial={false}>
            <MessageList
              messages={messages}
              onSuggestedPrompt={handleSuggestedPrompt}
              isLoading={isLoading}
            />
          </AnimatePresence>
        </div>
      </main>

      {/* ── Input ── */}
      <footer className="flex-shrink-0 border-t border-surface-700 bg-surface-800/80 backdrop-blur-sm">
        <div className="max-w-4xl mx-auto px-4 py-4">
          <InputBox
            value={input}
            onChange={setInput}
            onSend={handleSend}
            onStop={handleStop}
            isLoading={isLoading}
          />
          <p className="text-center text-xs text-slate-700 mt-2">
            Answers are AI-generated. Verify critical production decisions independently.
          </p>
        </div>
      </footer>
    </div>
  )
}
