import { Target } from 'lucide-react'

export default function Positions({ data }) {
  const allBots = data?.arenas ? Object.values(data.arenas).flatMap(a => a.bots || []) : [];
  const openPositions = allBots.filter(b => b.open_position || b.current_position === 'LONG' || b.current_position === 'SHORT');

  return (
    <div className="glass p-6 rounded-2xl">
      <h2 className="text-lg font-black mb-6 flex items-center gap-2">
        <Target className="text-primary-500" size={20} /> Open Positions & Targets
      </h2>
      <div className="overflow-x-auto custom-scroll">
        <table className="w-full text-left border-collapse text-sm">
          <thead>
            <tr className="border-b border-white/10 text-gray-400 font-bold uppercase tracking-wider text-[11px]">
              <th className="pb-4 pl-2">Bot Name</th>
              <th className="pb-4">Asset</th>
              <th className="pb-4 text-right">Entry Price</th>
              <th className="pb-4 text-right">Current Value</th>
              <th className="pb-4 text-right">Unrealized PnL</th>
              <th className="pb-4 text-right pr-2">Duration</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {openPositions.length === 0 ? (
              <tr>
                <td colSpan="6" className="py-8 text-center text-gray-500 font-bold">No open positions currently.</td>
              </tr>
            ) : (
              openPositions.map((bot) => (
                <tr key={bot.name} className="hover:bg-white/[0.02] transition-colors">
                  <td className="py-4 pl-2 font-bold text-white">{bot.name}</td>
                  <td className="py-4 font-mono text-gray-300">{bot.symbol}</td>
                  <td className="py-4 text-right font-mono">${bot.open_position && typeof bot.open_position.entry_price === 'number' ? bot.open_position.entry_price.toFixed(4) : '0.00'}</td>
                  <td className="py-4 text-right font-mono">${typeof bot.current_price === 'number' ? bot.current_price.toFixed(4) : '0.00'}</td>
                  <td className={`py-4 text-right font-bold ${(bot.open_position?.realized_pnl || 0) >= 0 ? 'text-success-400' : 'text-danger-400'}`}>
                    {(bot.open_position?.realized_pnl || 0) >= 0 ? '+' : ''}${typeof bot.open_position?.realized_pnl === 'number' ? bot.open_position.realized_pnl.toFixed(2) : '0.00'}
                  </td>
                  <td className="py-4 text-right pr-2 text-gray-400">Active</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
