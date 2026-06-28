import { ArrowLeft, Brain, History, Activity, Shield, TrendingUp, ShieldAlert, Cpu } from 'lucide-react'
import { motion } from 'framer-motion'

export default function BotDetailView({ bot, onBack, data }) {
  if (!bot) return null

  // Filter trades for this specific bot
  const botTrades = (data?.recent_trades || []).filter(t => t.bot_name === bot.name)

  const getRiskColor = (profile) => {
    if (profile?.includes('Conservative')) return 'text-success-400 bg-success-500/20 border-success-500/30'
    if (profile?.includes('Aggressive')) return 'text-danger-400 bg-danger-500/20 border-danger-500/30'
    if (profile?.includes('Moderate')) return 'text-primary-400 bg-primary-500/20 border-primary-500/30'
    return 'text-purple-400 bg-purple-500/20 border-purple-500/30'
  }

  return (
    <motion.div 
      initial={{ opacity: 0, x: 20 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: -20 }}
      className="space-y-6"
    >
      <button 
        onClick={onBack}
        className="flex items-center gap-2 text-gray-400 hover:text-white transition-colors text-sm font-bold bg-white/5 hover:bg-white/10 px-4 py-2 rounded-lg"
      >
        <ArrowLeft size={16} /> Back to Dashboard
      </button>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        {/* Bot Identity Card */}
        <div className="glass p-8 rounded-2xl border border-white/10 relative overflow-hidden flex flex-col justify-between">
          <div className="absolute -right-10 -bottom-10 opacity-5 text-white pointer-events-none">
            <Cpu size={200} />
          </div>
          <div>
            <div className="flex items-center gap-4 mb-6">
              <div className="h-16 w-16 rounded-2xl bg-gradient-to-tr from-gray-800 to-gray-600 flex items-center justify-center border border-white/10 shadow-lg">
                <Brain className="text-white" size={32} />
              </div>
              <div>
                <h2 className="text-3xl font-black text-white tracking-tight">{bot.name}</h2>
                <span className="text-xs font-bold text-gray-400 uppercase tracking-widest">{bot.arena}</span>
              </div>
            </div>

            <div className="space-y-4">
              <div>
                <div className="text-[10px] text-gray-500 font-bold uppercase mb-1">Target Symbol</div>
                <div className="text-lg font-mono text-gray-200">{bot.symbol || 'N/A'}</div>
              </div>
              
              <div>
                <div className="text-[10px] text-gray-500 font-bold uppercase mb-1">Risk Profile</div>
                <div className={`inline-block px-3 py-1 rounded-md text-[10px] font-black uppercase tracking-wider border ${getRiskColor(bot.risk_profile)}`}>
                  {bot.risk_profile || 'Unknown'}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Live Performance Stats */}
        <div className="lg:col-span-2 glass p-8 rounded-2xl border border-white/10">
          <h3 className="text-sm font-bold text-gray-400 uppercase tracking-widest mb-6 flex items-center gap-2">
            <Activity size={16} className="text-primary-400" /> Live Performance
          </h3>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
            <div className="bg-black/30 rounded-xl p-4 border border-white/5">
              <div className="text-[10px] text-gray-500 font-bold uppercase mb-1">Initial Capital</div>
              <div className="text-xl font-black text-white">${typeof bot.initial_capital === 'number' ? bot.initial_capital.toFixed(2) : '0.00'}</div>
            </div>
            <div className="bg-black/30 rounded-xl p-4 border border-white/5">
              <div className="text-[10px] text-gray-500 font-bold uppercase mb-1">Current Equity</div>
              <div className="text-xl font-black text-white">${typeof bot.total_equity === 'number' ? bot.total_equity.toFixed(2) : '0.00'}</div>
            </div>
            <div className="bg-black/30 rounded-xl p-4 border border-white/5">
              <div className="text-[10px] text-gray-500 font-bold uppercase mb-1">Net ROI</div>
              <div className={`text-xl font-black ${(bot.total_return_pct || 0) >= 0 ? 'text-success-400' : 'text-danger-400'}`}>
                {(bot.total_return_pct || 0) >= 0 ? '+' : ''}{typeof bot.total_return_pct === 'number' ? bot.total_return_pct.toFixed(2) : '0.00'}%
              </div>
            </div>
            <div className="bg-black/30 rounded-xl p-4 border border-white/5">
              <div className="text-[10px] text-gray-500 font-bold uppercase mb-1">Win Rate</div>
              <div className="text-xl font-black text-white">{typeof bot.win_rate === 'number' ? bot.win_rate.toFixed(1) : '0.0'}%</div>
            </div>
          </div>

          <div className="mt-6 bg-black/40 border border-primary-500/20 rounded-xl p-5 relative overflow-hidden">
            <div className="absolute top-0 right-0 w-1 h-full bg-primary-500 shadow-[0_0_20px_rgba(99,102,241,0.5)]"></div>
            <div className="text-[10px] text-primary-400 font-bold uppercase tracking-widest mb-2 flex items-center gap-2">
              <Brain size={14} /> Active Engine Thoughts
            </div>
            <div className="text-sm font-mono text-gray-300 leading-relaxed">
              {bot.thinking || "Waiting for signal..."}
            </div>
          </div>
        </div>

      </div>

      {/* Trade Ledger */}
      <div className="glass p-8 rounded-2xl border border-white/10">
        <h3 className="text-sm font-bold text-gray-400 uppercase tracking-widest mb-6 flex items-center gap-2">
          <History size={16} className="text-white" /> Isolated Trade Ledger
        </h3>
        
        {botTrades.length === 0 ? (
          <div className="text-center py-10 text-gray-500 font-bold border border-dashed border-white/10 rounded-xl">
            No trades executed by {bot.name} yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="text-[10px] uppercase font-black text-gray-500 border-b border-white/10">
                <tr>
                  <th className="py-4 pl-2">Time</th>
                  <th className="py-4">Side</th>
                  <th className="py-4">Amount</th>
                  <th className="py-4">Price</th>
                  <th className="py-4 text-right">Value (USD)</th>
                  <th className="py-4 text-right pr-2">Realized PnL</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {botTrades.map((trade) => (
                  <tr key={trade.id} className="hover:bg-white/[0.02] transition-colors">
                    <td className="py-4 pl-2 font-mono text-xs text-gray-400">{trade.timestamp.split(' ')[1]}</td>
                    <td className="py-4">
                      <span className={`px-2 py-1 rounded text-[9px] font-black uppercase tracking-wider
                        ${trade.side === 'BUY' ? 'bg-success-500/20 text-success-400 border border-success-500/30' : 'bg-danger-500/20 text-danger-400 border border-danger-500/30'}`}>
                        {trade.side}
                      </span>
                    </td>
                    <td className="py-4 font-mono text-gray-300">{typeof trade.amount === 'number' ? (trade.amount > 1000 ? trade.amount.toLocaleString(undefined, {maximumFractionDigits: 0}) : trade.amount.toFixed(4)) : trade.amount}</td>
                    <td className="py-4 font-mono text-gray-300">${typeof trade.price === 'number' ? (trade.price < 0.01 ? trade.price.toFixed(8) : trade.price.toFixed(4)) : trade.price}</td>
                    <td className="py-4 text-right font-mono text-white">${typeof trade.total_usd === 'number' ? trade.total_usd.toFixed(2) : '0.00'}</td>
                    <td className={`py-4 text-right pr-2 font-bold ${(trade.realized_pnl || 0) >= 0 ? 'text-success-400' : 'text-danger-400'}`}>
                      {trade.realized_pnl === null ? '-' : `${trade.realized_pnl >= 0 ? '+' : ''}$${typeof trade.realized_pnl === 'number' ? trade.realized_pnl.toFixed(2) : '0.00'}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

    </motion.div>
  )
}
