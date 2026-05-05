import React, { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { vscDarkPlus } from 'react-syntax-highlighter/dist/cjs/styles/prism'
import { Copy, Check, Database, User, Wrench, BookOpen, ChevronDown, ChevronUp } from 'lucide-react'
import { ChatMessage, formatTimestamp } from '@/utils/messageHandler'
import { SourceDocument } from '@/utils/api'
import clsx from 'clsx'

interface Props {
  message: ChatMessage
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  return (
    <button
      onClick={copy}
      className="flex items-center gap-1 text-xs text-slate-400 hover:text-slate-200 transition-colors"
    >
      {copied ? <Check size={12} className="text-green-400" /> : <Copy size={12} />}
      {copied ? 'Copied!' : 'Copy'}
    </button>
  )
}

function CodeBlock({ language, code }: { language: string; code: string }) {
  return (
    <div className="rounded-lg overflow-hidden border border-surface-500 my-3">
      <div className="code-header">
        <span className="text-brand-400 font-semibold">{language || 'code'}</span>
        <CopyButton text={code} />
      </div>
      <SyntaxHighlighter
        language={language || 'text'}
        style={vscDarkPlus}
        customStyle={{
          margin: 0,
          borderRadius: 0,
          fontSize: '0.8rem',
          lineHeight: '1.6',
          background: '#0d1117',
        }}
        showLineNumbers={code.split('\n').length > 5}
      >
        {code}
      </SyntaxHighlighter>
    </div>
  )
}

function SourceCard({ source }: { source: SourceDocument }) {
  const [expanded, setExpanded] = useState(false)
  const relevancePct = Math.round(source.relevance_score * 100)
  return (
    <div className="source-card rounded-lg p-3 mb-2">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between text-left"
      >
        <div className="flex items-center gap-2">
          <BookOpen size={12} className="text-brand-400 flex-shrink-0" />
          <span className="text-xs font-medium text-brand-300 truncate">{source.title}</span>
        </div>
        <div className="flex items-center gap-2 ml-2 flex-shrink-0">
          <span className="text-xs text-slate-500">{relevancePct}% match</span>
          {expanded ? <ChevronUp size={12} className="text-slate-500" /> : <ChevronDown size={12} className="text-slate-500" />}
        </div>
      </button>
      {expanded && (
        <p className="mt-2 text-xs text-slate-400 leading-relaxed border-t border-surface-500 pt-2">
          {source.content}
        </p>
      )}
    </div>
  )
}

function TypingIndicator() {
  return (
    <div className="flex items-center gap-1 py-2 px-1">
      <span className="typing-dot" />
      <span className="typing-dot" />
      <span className="typing-dot" />
    </div>
  )
}

export default function MessageBubble({ message }: Props) {
  const isUser = message.role === 'user'
  const isStreaming = message.status === 'streaming'

  return (
    <div
      className={clsx(
        'flex gap-3 animate-slide-up',
        isUser ? 'flex-row-reverse' : 'flex-row',
      )}
    >
      {/* Avatar */}
      <div
        className={clsx(
          'flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center mt-1',
          isUser
            ? 'bg-gradient-to-br from-brand-500 to-brand-700'
            : 'bg-gradient-to-br from-accent-purple to-accent-blue',
        )}
      >
        {isUser ? (
          <User size={14} className="text-white" />
        ) : (
          <Database size={14} className="text-white" />
        )}
      </div>

      {/* Bubble */}
      <div className={clsx('flex flex-col max-w-[80%]', isUser ? 'items-end' : 'items-start')}>
        <div
          className={clsx(
            'rounded-2xl px-4 py-3 shadow-lg',
            isUser
              ? 'bg-gradient-to-br from-brand-600 to-brand-700 text-white rounded-tr-sm'
              : 'bg-surface-700 border border-surface-500 rounded-tl-sm',
          )}
        >
          {isUser ? (
            <p className="text-sm leading-relaxed whitespace-pre-wrap">{message.content}</p>
          ) : isStreaming && !message.content ? (
            <TypingIndicator />
          ) : (
            <div className="markdown-body text-sm">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  code({ className, children, ...props }) {
                    const match = /language-(\w+)/.exec(className ?? '')
                    const code = String(children).replace(/\n$/, '')
                    if (match) {
                      return <CodeBlock language={match[1]} code={code} />
                    }
                    return (
                      <code className={className} {...props}>
                        {children}
                      </code>
                    )
                  },
                  pre({ children }) {
                    return <>{children}</>
                  },
                }}
              >
                {message.content}
              </ReactMarkdown>
              {isStreaming && (
                <span className="inline-block w-0.5 h-4 bg-brand-400 ml-0.5 animate-pulse" />
              )}
            </div>
          )}
        </div>

        {/* Footer: timestamp + copy */}
        <div
          className={clsx(
            'flex items-center gap-3 mt-1 px-1',
            isUser ? 'flex-row-reverse' : 'flex-row',
          )}
        >
          <span className="text-xs text-slate-600">
            {formatTimestamp(message.timestamp)}
          </span>
          {!isUser && message.content && message.status === 'done' && (
            <CopyButton text={message.content} />
          )}
        </div>

        {/* Sources */}
        {!isUser && message.sources && message.sources.length > 0 && (
          <div className="mt-3 w-full">
            <p className="text-xs text-slate-500 mb-2 flex items-center gap-1">
              <BookOpen size={10} />
              Sources from knowledge base
            </p>
            {message.sources.map((s, i) => (
              <SourceCard key={i} source={s} />
            ))}
          </div>
        )}

        {/* Tool results badge */}
        {!isUser && message.toolResults && message.toolResults.length > 0 && (
          <div className="mt-2 flex items-center gap-1.5">
            <Wrench size={10} className="text-accent-cyan" />
            <span className="text-xs text-accent-cyan">
              {message.toolResults.length} tool{message.toolResults.length > 1 ? 's' : ''} executed
            </span>
          </div>
        )}
      </div>
    </div>
  )
}
