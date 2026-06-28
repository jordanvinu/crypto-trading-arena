import { Server, BrainCircuit, TrendingUp, Trophy } from 'lucide-react'
import TradingViewChart from '../Charts/TradingViewChart'
import PortfolioChart from '../Charts/PortfolioChart'

export default function Overview({ data, onSelectBot }) {
  const algoEq = data?.algo_balance_now || 900.00;
  const algoRet = data?.algo_return_pct || 0.00;
  
  const autoEq = data?.auto_balance_now || 200.00;
  const autoRet = data?.auto_return_pct || 0.00;
  
  const allBots = data?.arenas ? Object.values(data.arenas).flatMap(a => a.bots || []) : [];
  
  // Sort bots by return descending
  const sortedBots = [...allBots].sort((a, b) => (b.total_return_pct || 0) - (a.total_return_pct || 0));

  return (
    <div className="space-y-6">
      
      {/* Global Portfolio Chart */}
      {data?.portfolio_history && <PortfolioChart historyData={data.portfolio_history} />}

      {/* Global Metrics */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        {/* Algo Box */}
        <div className="glass p-6 rounded-2xl relative overflow-hidden group border-l-4 border-primary-500">
          <div className="absolute -right-4 -bottom-4 opacity-5 text-6xl text-primary-500 group-hover:scale-110 transition-transform duration-500">
            <Server size={120} />
          </div>
          <span className="text-[10px] font-bold text-gray-400 uppercase tracking-widest">
            Experiment 1: Algorithmic Arenas
          </span>
          <div className="flex items-baseline gap-3 mt-3">
            <span className="text-4xl font-black text-white tracking-tight">${typeof algoEq === 'number' ? algoEq.toFixed(2) : '0.00'}</span>
            <span className={`text-sm font-bold bg-opacity-10 px-2 py-0.5 rounded-md flex items-center gap-1 ${(algoRet || 0) >= 0 ? 'text-success-400 bg-success-500' : 'text-danger-400 bg-danger-500'}`}>
              <TrendingUp size={12} className={(algoRet || 0) < 0 ? 'rotate-180' : ''} /> {(algoRet || 0) >= 0 ? '+' : ''}{typeof algoRet === 'number' ? algoRet.toFixed(2) : '0.00'}%
            </span>
          </div>
          <div className="text-[11px] text-gray-500 mt-4 font-semibold">
            Starting Capital: <span className="text-gray-300">$900.00</span>
          </div>
        </div>

        {/* AI Box */}
        <div className="glass p-6 rounded-2xl relative overflow-hidden group border-l-4 border-accent-500">
          <div className="absolute -right-4 -bottom-4 opacity-5 text-6xl text-accent-500 group-hover:scale-110 transition-transform duration-500">
            <BrainCircuit size={120} />
          </div>
          <span className="text-[10px] font-bold text-gray-400 uppercase tracking-widest">
            Experiment 2: Autonomous Intelligence
          </span>
          <div className="flex items-baseline gap-3 mt-3">
            <span className="text-4xl font-black text-white tracking-tight">${typeof autoEq === 'number' ? autoEq.toFixed(2) : '0.00'}</span>
            <span className={`text-sm font-bold bg-opacity-10 px-2 py-0.5 rounded-md flex items-center gap-1 ${(autoRet || 0) >= 0 ? 'text-success-400 bg-success-500' : 'text-danger-400 bg-danger-500'}`}>
              <TrendingUp size={12} className={(autoRet || 0) < 0 ? 'rotate-180' : ''} /> {(autoRet || 0) >= 0 ? '+' : ''}{typeof autoRet === 'number' ? autoRet.toFixed(2) : '0.00'}%
            </span>
          </div>
          <div className="text-[11px] text-gray-500 mt-4 font-semibold">
            Starting Capital: <span className="text-gray-300">$200.00</span>
          </div>
        </div>

      </div>

      {/* Candlestick Chart */}
      <TradingViewChart />

      {/* Leaderboard */}
      <div className="glass p-6 rounded-2xl">
        <h2 className="text-lg font-black mb-6 flex items-center gap-2">
          <Trophy className="text-amber-400" size={20} /> Arena Leaderboard
        </h2>
        <div className="overflow-x-auto custom-scroll pb-2">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-white/10 text-gray-400 font-bold uppercase tracking-wider text-[11px]">
                <th className="pb-4 pl-2">Rank</th>
                <th className="pb-4">Bot Name</th>
                <th className="pb-4">Arena</th>
                <th className="pb-4">Symbol</th>
                <th className="pb-4 text-right">Win Rate</th>
                <th className="pb-4 text-right pr-2">Return</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {sortedBots.map((bot, idx) => (
                <tr 
                  key={bot.name} 
                  onClick={() => onSelectBot && onSelectBot(bot)}
                  className="hover:bg-white/[0.05] transition-colors cursor-pointer group"
                >
                  <td className={`py-4 pl-2 font-black group-hover:text-white transition-colors ${idx === 0 ? 'text-amber-400' : idx === 1 ? 'text-gray-300' : 'text-amber-700'}`}>#{idx + 1}</td>
                  <td className="py-4 font-bold text-white">{bot.name}</td>
                  <td className="py-4">
                    <span className="text-[10px] bg-white/10 text-gray-300 px-2 py-1 rounded-md font-bold uppercase tracking-wide">
                      {bot.arena}
                    </span>
                  </td>
                  <td className="py-4 font-mono text-gray-300">{bot.symbol || 'N/A'}</td>
                  <td className="py-4 text-right font-bold text-gray-400">{typeof bot.win_rate === 'number' ? bot.win_rate.toFixed(1) : '0.0'}%</td>
                  <td className={`py-4 text-right pr-2 font-black ${(bot.total_return_pct || 0) >= 0 ? 'text-success-400' : 'text-danger-400'}`}>
                    {(bot.total_return_pct || 0) >= 0 ? '+' : ''}{typeof bot.total_return_pct === 'number' ? bot.total_return_pct.toFixed(2) : '0.00'}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
