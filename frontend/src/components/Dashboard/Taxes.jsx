import { Landmark, Receipt, Building2, Percent } from 'lucide-react'

export default function Taxes({ data }) {
  // Use real data if available
  const totalBalanceNow = data?.total_balance_now ?? 1200;
  const totalBalanceStart = data?.total_balance_start ?? 1200;
  
  // Simulated PnL (Taxes only apply to positive realized PnL in reality, but we use net PnL for the estimate)
  const totalPnL = Math.max(0, totalBalanceNow - totalBalanceStart);
  const standardTax = totalPnL * 0.35;
  const refundTax = totalPnL * 0.05;

  return (
    <div className="glass p-8 rounded-2xl border border-primary-500/20 relative overflow-hidden">
      <div className="absolute -right-10 -bottom-10 opacity-5 text-primary-500 pointer-events-none">
        <Landmark size={200} />
      </div>
      
      <h2 className="text-xl font-black mb-2 text-white flex items-center gap-3">
        <Receipt className="text-success-400" size={24} /> 
        Malta Corporate Tax Estimator
      </h2>
      
      <p className="text-xs text-gray-400 font-medium mb-8 max-w-3xl leading-relaxed">
        Under Maltese law, habitual day trading of crypto assets is generally treated as <strong className="text-primary-300">Trading Income</strong> rather than capital gains. 
        This subjects the profits to the standard corporate tax rate of 35%. However, if structured through a Malta holding company owned by non-resident shareholders, 
        the <strong className="text-success-400">6/7ths Refund Scheme</strong> can reduce the effective tax rate to just 5%. 
        <br/><br/>
        <em className="text-gray-500">Disclaimer: This is an automated estimate for educational purposes, not formal tax advice.</em>
      </p>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Realized PnL */}
        <div className="bg-black/40 border border-white/5 rounded-xl p-6">
          <span className="text-[10px] uppercase tracking-wider font-bold text-gray-500">Gross Realized PnL</span>
          <div className="text-3xl font-black text-white mt-2">${totalPnL.toFixed(2)}</div>
          <div className="text-xs text-gray-400 mt-2">Total profit closed out from trades</div>
        </div>
        
        {/* Standard Tax */}
        <div className="bg-danger-500/5 border border-danger-500/20 rounded-xl p-6 relative overflow-hidden">
          <div className="absolute top-0 right-0 p-4 opacity-20 text-danger-500"><Building2 size={32} /></div>
          <span className="text-[10px] uppercase tracking-wider font-bold text-danger-400">Standard Tax (35%)</span>
          <div className="text-3xl font-black text-white mt-2">${standardTax.toFixed(2)}</div>
          <div className="text-xs text-danger-500/70 mt-2 font-semibold">Without refund scheme</div>
        </div>
        
        {/* Effective Tax */}
        <div className="bg-success-500/10 border border-success-500/30 rounded-xl p-6 relative overflow-hidden shadow-[0_0_20px_rgba(16,185,129,0.15)]">
          <div className="absolute top-0 right-0 p-4 opacity-20 text-success-500"><Percent size={32} /></div>
          <span className="text-[10px] uppercase tracking-wider font-bold text-success-400">Effective Tax (5%)</span>
          <div className="text-3xl font-black text-success-300 mt-2">${refundTax.toFixed(2)}</div>
          <div className="text-xs text-success-500/70 mt-2 font-semibold">Optimal Malta structure</div>
        </div>
      </div>
    </div>
  )
}
