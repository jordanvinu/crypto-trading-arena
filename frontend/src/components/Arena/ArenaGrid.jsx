import { useState } from 'react'
import { motion } from 'framer-motion'
import { Hexagon, Lock, Eye } from 'lucide-react'

export default function ArenaGrid({ data, onSelectBot }) {
  const [activeFilter, setActiveFilter] = useState('Crypto')
  
  const allBots = data?.arenas ? Object.values(data.arenas).flatMap(a => 
    (a.bots || []).map(b => ({ ...b, arena: (a.name || '').includes('Crypto') ? 'Crypto' : (a.name || '').includes('Stocks') ? 'Stocks' : (a.name || '').includes('pump.fun') ? 'Meme' : (a.name || '').includes('Autonomous') ? 'Autonomous' : 'Arbitrage' }))
  ) : [];
  
  // Filter bots based on active tab
  const bots = activeFilter === 'All' ? allBots : allBots.filter(b => b.arena === activeFilter);
  
  // Ensure we always have some filter categories
  const categories = ['Crypto', 'Stocks', 'Meme', 'Arbitrage', 'Autonomous'];

  return (
    <div className="space-y-4">
      {/* Arena Navigation */}
      <div className="flex border-b border-white/5 gap-2 overflow-x-auto pb-1 custom-scroll">
        {categories.map((tab) => (
          <button 
            key={tab}
            onClick={() => setActiveFilter(tab)}
            className={`px-6 py-3 text-xs font-bold rounded-t-xl transition-all duration-300 border-b-2
              ${activeFilter === tab 
                ? 'border-purple-500 text-white bg-purple-500/10' 
                : 'border-transparent text-gray-400 hover:text-white hover:bg-white/5'}`}
          >
            {tab}
          </button>
        ))}
      </div>

      {/* Bot Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {bots.map((bot, i) => (
            <motion.div
              key={bot.name}
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ delay: i * 0.05 }}
              onClick={() => onSelectBot && onSelectBot(bot)}
              className="glass p-5 rounded-2xl border border-white/5 relative overflow-hidden group cursor-pointer hover:border-white/20 transition-all hover:shadow-[0_0_30px_rgba(255,255,255,0.05)]"
            >
              <div className="absolute -right-4 -bottom-4 opacity-10 group-hover:scale-110 transition-transform duration-500">
                {bot.status === 'Locked' ? <Lock size={120} /> : <Hexagon size={120} />}
              </div>
              <div className="flex justify-between items-start mb-4">
              <div className="flex items-center gap-3">
                <div className={`h-10 w-10 rounded-xl flex items-center justify-center
                  ${bot.name === 'ATLAS' ? 'bg-primary-500/20 text-primary-400' : 
                    bot.name === 'Dara' ? 'bg-pink-500/20 text-pink-400' : 'bg-white/10 text-gray-300'}`}>
                  {bot.name === 'Dara' ? <Eye size={20} /> : <Hexagon size={20} />}
                </div>
                <div>
                  <h3 className="font-black text-white">{bot.name}</h3>
                  <div className="text-[10px] text-gray-400 font-mono mt-0.5">{bot.symbol}</div>
                </div>
              </div>
              <div className={`px-2 py-1 rounded text-[9px] font-black uppercase tracking-wider
                ${bot.open_position ? 'bg-success-500/20 text-success-400 border border-success-500/30' : 
                  'bg-gray-500/20 text-gray-400 border border-gray-500/30'}`}>
                {bot.open_position ? 'LONG' : 'FLAT'}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4 mt-2">
              <div className="bg-black/30 rounded-xl p-3 border border-white/5">
                <div className="text-[10px] text-gray-500 font-bold uppercase mb-1">Equity</div>
                <div className="text-lg font-black text-white">${typeof bot.total_equity === 'number' ? bot.total_equity.toFixed(2) : '0.00'}</div>
              </div>
              <div className="bg-black/30 rounded-xl p-3 border border-white/5">
                <div className="text-[10px] text-gray-500 font-bold uppercase mb-1">Net ROI</div>
                <div className={`text-lg font-black ${(bot.total_return_pct || 0) >= 0 ? 'text-success-400' : 'text-danger-400'}`}>
                  {(bot.total_return_pct || 0) >= 0 ? '+' : ''}{typeof bot.total_return_pct === 'number' ? bot.total_return_pct.toFixed(2) : '0.00'}%
                </div>
              </div>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  )
}
