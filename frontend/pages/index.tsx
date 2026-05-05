import dynamic from 'next/dynamic'

// Disable SSR for ChatInterface (uses sessionStorage + browser APIs)
const ChatInterface = dynamic(() => import('@/components/ChatInterface'), {
  ssr: false,
  loading: () => (
    <div className="flex items-center justify-center h-screen bg-surface-900">
      <div className="flex flex-col items-center gap-4">
        <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-brand-600 to-accent-purple animate-pulse" />
        <p className="text-slate-500 text-sm">Loading Data Engineering Assistant...</p>
      </div>
    </div>
  ),
})

export default function Home() {
  return <ChatInterface />
}
