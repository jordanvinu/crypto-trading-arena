import { Banknote, Zap, TrendingUp } from 'lucide-react'

export default function Earnings({ data }) {
  const totalBalanceNow = data?.total_balance_now ?? 1200;
  const totalBalanceStart = data?.total_balance_start ?? 1200;
  
  const totalPnL = totalBalanceNow - totalBalanceStart;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      {/* Strategy 1 */}
      <div className="glass p-8 rounded-2xl relative overflow-hidden group">
        <div className="absolute -right-6 -bottom-6 opacity-5 text-success-500 group-hover:scale-110 transition-transform duration-500">
          <Banknote size={160} />
        </div>
        <div className="flex justify-between items-start mb-6">
          <div>
            <span className="px-2.5 py-1 text-[9px] font-bold uppercase tracking-wider rounded-md bg-success-500/20 text-success-400">Strategy 1</span>
            <h3 className="text-xl font-black text-white mt-3">Passive Income</h3>
            <p className="text-xs text-gray-400 mt-1.5 font-medium leading-relaxed">Goal: Pocket $100 a day to achieve stable passive income.</p>
          </div>
        </div>
        <div className="space-y-4 mt-8">
          <div className="flex justify-between items-end">
            <span className="text-4xl font-black text-success-400">${Math.min(100, totalPnL).toFixed(2)}</span>
            <span className="text-xs font-bold text-gray-500 mb-1">/ $100.00 (Today)</span>
          </div>
          <div className="w-full bg-black/50 rounded-full h-2 overflow-hidden border border-white/5">
            <div className="bg-success-500 h-full rounded-full shadow-[0_0_15px_rgba(16,185,129,0.5)] transition-all duration-1000" style={{ width: `${Math.min(100, (totalPnL / 100) * 100)}%` }}></div>
          </div>
          <p className="text-[10px] text-gray-500 text-right font-bold uppercase tracking-wider">{Math.min(100, (totalPnL / 100) * 100).toFixed(1)}% of daily goal</p>
        </div>
      </div>

      {/* Strategy 2 */}
      <div className="glass p-8 rounded-2xl relative overflow-hidden group border border-primary-500/20 shadow-[0_0_20px_rgba(99,102,241,0.05)]">
        <div className="absolute -right-6 -bottom-6 opacity-5 text-primary-500 group-hover:scale-110 transition-transform duration-500">
          <Zap size={160} />
        </div>
        <div className="flex justify-between items-start mb-6">
          <div>
            <span className="px-2.5 py-1 text-[9px] font-bold uppercase tracking-wider rounded-md bg-primary-500/20 text-primary-400">Strategy 2</span>
            <h3 className="text-xl font-black text-white mt-3">Double & Reset</h3>
            <p className="text-xs text-gray-400 mt-1.5 font-medium leading-relaxed">Goal: Reinvest until capital reaches 2x ($2,400), then pocket profit & reset.</p>
          </div>
        </div>
        <div className="space-y-4 mt-8">
          <div className="flex justify-between items-end">
            <span className="text-4xl font-black text-primary-400">${totalBalanceNow.toFixed(2)}</span>
            <span className="text-xs font-bold text-gray-500 mb-1">/ ${(totalBalanceStart * 2).toFixed(2)}</span>
          </div>
          <div className="w-full bg-black/50 rounded-full h-2 overflow-hidden border border-white/5">
            <div className="bg-primary-500 h-full rounded-full shadow-[0_0_15px_rgba(99,102,241,0.5)] transition-all duration-1000" style={{ width: `${Math.max(0, Math.min(100, (totalBalanceNow / (totalBalanceStart * 2)) * 100))}%` }}></div>
          </div>
          <p className="text-[10px] text-gray-500 text-right font-bold uppercase tracking-wider">{((totalBalanceNow / (totalBalanceStart * 2)) * 100).toFixed(1)}% towards 2x milestone</p>
        </div>
      </div>

      {/* Strategy 3 */}
      <div className="glass p-8 rounded-2xl relative overflow-hidden group">
        <div className="absolute -right-6 -bottom-6 opacity-5 text-accent-500 group-hover:scale-110 transition-transform duration-500">
          <TrendingUp size={160} />
        </div>
        <div className="flex justify-between items-start mb-6">
          <div>
            <span className="px-2.5 py-1 text-[9px] font-bold uppercase tracking-wider rounded-md bg-accent-500/20 text-accent-400">Strategy 3</span>
            <h3 className="text-xl font-black text-white mt-3">Compound Growth</h3>
            <p className="text-xs text-gray-400 mt-1.5 font-medium leading-relaxed">Goal: Never pocket anything. Keep reusing capital to achieve exponential growth.</p>
          </div>
        </div>
        <div className="space-y-4 mt-8">
          <div className="flex justify-between items-end">
            <span className={`text-4xl font-black ${totalPnL >= 0 ? 'text-accent-400' : 'text-danger-400'}`}>
              {((totalPnL / totalBalanceStart) * 100).toFixed(2)}%
            </span>
            <span className="text-xs font-bold text-gray-500 mb-1">Total ROI</span>
          </div>
          <div className="bg-black/30 rounded-xl border border-white/5 p-4 mt-2">
            <div className="flex justify-between text-[11px] text-gray-400 mb-2">
              <span>Initial Capital:</span>
              <span className="font-bold text-gray-300">${totalBalanceStart.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-[11px] text-gray-400">
              <span>Total Profit:</span>
              <span className={`font-bold ${totalPnL >= 0 ? 'text-white' : 'text-danger-400'}`}>
                {totalPnL >= 0 ? '+' : ''}${totalPnL.toFixed(2)}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
