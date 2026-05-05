import React, { useEffect, useRef } from 'react'
import { Database, Sparkles } from 'lucide-react'
import MessageBubble from './MessageBubble'
import { ChatMessage } from '@/utils/messageHandler'
import { SUGGESTED_PROMPTS } from '@/utils/messageHandler'

interface Props {
  messages: ChatMessage[]
  onSuggestedPrompt: (prompt: string) => void
  isLoading: boolean
}

function EmptyState({ onSuggestedPrompt }: { onSuggestedPrompt: (p: string) => void }) {
  return (
    <div className="flex flex-col items-center justify-center h-full px-6 py-12 text-center">
      {/* Hero icon */}
      <div className="relative mb-6">
        <div className="w-20 h-20 rounded-2xl bg-gradient-to-br from-brand-600 to-accent-purple flex items-center justify-center shadow-2xl">
          <Database size={36} className="text-white" />
        </div>
        <div className="absolute -top-1 -right-1 w-6 h-6 rounded-full bg-accent-cyan flex items-center justify-center">
          <Sparkles size={12} className="text-white" />
        </div>
      </div>

      <h2 className="text-2xl font-bold gradient-text mb-2">
        Data Engineering Assistant
      </h2>
      <p className="text-slate-400 text-sm mb-8 max-w-md leading-relaxed">
        Ask me anything about data pipelines, Snowflake, dbt, Airflow, SQL optimization,
        AWS data services, and more. I&apos;m powered by RAG + Claude AI.
      </p>

      {/* Suggested prompts grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full max-w-2xl">
        {SUGGESTED_PROMPTS.slice(0, 6).map((prompt, i) => (
          <button
            key={i}
            onClick={() => onSuggestedPrompt(prompt)}
            className="text-left p-3 rounded-xl border border-surface-500 bg-surface-700 hover:border-brand-500 hover:bg-surface-600 transition-all duration-200 group"
          >
            <p className="text-xs text-slate-300 group-hover:text-white leading-relaxed">
              {prompt}
            </p>
          </button>
        ))}
      </div>
    </div>
  )
}

export default function MessageList({ messages, onSuggestedPrompt, isLoading }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isLoading])

  if (messages.length === 0 && !isLoading) {
    return <EmptyState onSuggestedPrompt={onSuggestedPrompt} />
  }

  return (
    <div className="flex flex-col gap-6 px-4 py-6">
      {messages.map((msg) => (
        <MessageBubble key={msg.id} message={msg} />
      ))}
      <div ref={bottomRef} />
    </div>
  )
}
