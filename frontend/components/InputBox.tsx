import React, { useRef, useEffect, KeyboardEvent } from 'react'
import { Send, Square } from 'lucide-react'
import clsx from 'clsx'

interface Props {
  value: string
  onChange: (v: string) => void
  onSend: () => void
  onStop?: () => void
  isLoading: boolean
  disabled?: boolean
}

export default function InputBox({ value, onChange, onSend, onStop, isLoading, disabled }: Props) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Auto-resize textarea
  useEffect(() => {
    const ta = textareaRef.current
    if (!ta) return
    ta.style.height = 'auto'
    ta.style.height = `${Math.min(ta.scrollHeight, 200)}px`
  }, [value])

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !isLoading) {
      e.preventDefault()
      if (value.trim()) onSend()
    }
  }

  const canSend = value.trim().length > 0 && !isLoading && !disabled

  return (
    <div className="border border-surface-500 rounded-2xl bg-surface-700 focus-within:border-brand-500 transition-colors duration-200 shadow-lg">
      <div className="flex items-end gap-3 p-3">
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask about data pipelines, Snowflake, dbt, SQL optimization..."
          rows={1}
          disabled={disabled}
          className={clsx(
            'flex-1 bg-transparent text-slate-100 placeholder-slate-500 text-sm',
            'resize-none outline-none leading-relaxed',
            'min-h-[40px] max-h-[200px] py-2',
            disabled && 'opacity-50 cursor-not-allowed',
          )}
        />

        {isLoading ? (
          <button
            onClick={onStop}
            className="flex-shrink-0 w-9 h-9 rounded-xl bg-red-600 hover:bg-red-500 flex items-center justify-center transition-colors"
            title="Stop generating"
          >
            <Square size={14} className="text-white fill-white" />
          </button>
        ) : (
          <button
            onClick={onSend}
            disabled={!canSend}
            className={clsx(
              'flex-shrink-0 w-9 h-9 rounded-xl flex items-center justify-center transition-all duration-200',
              canSend
                ? 'bg-brand-600 hover:bg-brand-500 btn-glow text-white'
                : 'bg-surface-600 text-slate-600 cursor-not-allowed',
            )}
            title="Send message (Enter)"
          >
            <Send size={14} />
          </button>
        )}
      </div>

      <div className="px-4 pb-2 flex items-center justify-between">
        <p className="text-xs text-slate-600">
          Press <kbd className="bg-surface-600 px-1 py-0.5 rounded text-slate-500">Enter</kbd> to send,{' '}
          <kbd className="bg-surface-600 px-1 py-0.5 rounded text-slate-500">Shift+Enter</kbd> for newline
        </p>
        <span className={clsx('text-xs', value.length > 9000 ? 'text-red-400' : 'text-slate-600')}>
          {value.length}/10000
        </span>
      </div>
    </div>
  )
}
