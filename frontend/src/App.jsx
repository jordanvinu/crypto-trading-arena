import { useState, useEffect, useRef } from 'react'
import { Activity, Server, Coins, CheckCircle2 } from 'lucide-react'
import { motion } from 'framer-motion'
import Overview from './components/Dashboard/Overview'
import Positions from './components/Dashboard/Positions'
import Taxes from './components/Dashboard/Taxes'
import Earnings from './components/Dashboard/Earnings'
import ArenaGrid from './components/Arena/ArenaGrid'
import BotDetailView from './components/Dashboard/BotDetailView'

function App() {
  const [activeTab, setActiveTab] = useState('overview')
  const [selectedBot, setSelectedBot] = useState(null)
  const [data, setData] = useState(null)
  
  useEffect(() => {
    const fetchData = async () => {
      try {
        const response = await fetch('/data/dashboard_data.json')
        const json = await response.json()
        setData(json)
      } catch (error) {
        console.error('Failed to fetch dashboard data', error)
      }
    }
    
    fetchData()
    const interval = setInterval(fetchData, 5000)
    return () => clearInterval(interval)
  }, [])

  return (
    <div className="min-h-screen text-gray-100 flex flex-col">
      {/* Header */}
      <header className="border-b border-white/5 bg-black/40 backdrop-blur-xl sticky top-0 z-50 px-6 py-4">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-4">
          
          <div className="flex items-center gap-4">
            <div className="h-12 w-12 rounded-2xl bg-gradient-to-tr from-primary-500 via-purple-500 to-accent-500 flex items-center justify-center shadow-[0_0_20px_rgba(99,102,241,0.3)]">
              <Activity className="text-white" size={24} />
            </div>
            <div>
              <h1 className="text-2xl font-black tracking-tight bg-gradient-to-r from-white via-gray-200 to-gray-400 bg-clip-text text-transparent">
                Antigravity Arena
              </h1>
              <p className="text-[10px] text-primary-400 font-bold uppercase tracking-widest mt-0.5">
                12-Bot Quantitative Terminal
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            {/* System Status */}
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-success-500/10 border border-success-500/20">
              <motion.span 
                animate={{ opacity: [1, 0.5, 1] }} 
                transition={{ duration: 1.5, repeat: Infinity }}
                className="h-2 w-2 rounded-full bg-success-500"
              />
              <span className="text-[10px] font-bold text-success-400 uppercase tracking-widest">Engine Live</span>
            </div>
            
            {/* VPS Status */}
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-primary-500/10 border border-primary-500/20">
              <Server size={12} className="text-primary-400" />
              <span className="text-[10px] font-bold text-primary-300">VPS: <span className="text-white">48MB</span></span>
            </div>
          </div>

        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-6 flex flex-col gap-8">
        
        {/* Navigation */}
        {!selectedBot && (
          <div className="flex items-center gap-2 border-b border-white/5 pb-2 overflow-x-auto custom-scroll">
            {['overview', 'positions', 'taxes', 'earnings'].map((tab) => (
              <button 
                key={tab}
                onClick={() => setActiveTab(tab)}
                className={`px-5 py-2.5 rounded-xl text-sm font-bold transition-all duration-300 whitespace-nowrap capitalize
                  ${activeTab === tab 
                    ? 'bg-primary-500/20 text-primary-400 border border-primary-500/30 shadow-[0_0_15px_rgba(99,102,241,0.15)]' 
                    : 'bg-transparent text-gray-500 hover:text-gray-300'}`}
              >
                {tab}
              </button>
            ))}
          </div>
        )}

        {/* Dynamic Views */}
        <motion.div
          key={selectedBot ? 'bot-detail' : activeTab}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
        >
          {selectedBot ? (
            <BotDetailView bot={selectedBot} data={data} onBack={() => setSelectedBot(null)} />
          ) : (
            <>
              {activeTab === 'overview' && (
                <div className="space-y-8">
                  <Overview data={data} onSelectBot={setSelectedBot} />
                  <ArenaGrid data={data} onSelectBot={setSelectedBot} />
                </div>
              )}
              {activeTab === 'positions' && <Positions data={data} />}
              {activeTab === 'taxes' && <Taxes data={data} />}
              {activeTab === 'earnings' && <Earnings data={data} />}
            </>
          )}
        </motion.div>

      </main>
    </div>
  )
}

export default App
