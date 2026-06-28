import { useEffect, useRef } from 'react'
import { createChart, CandlestickSeries } from 'lightweight-charts'

export default function TradingViewChart() {
  const chartContainerRef = useRef()
  const chartRef = useRef(null)

  useEffect(() => {
    if (!chartContainerRef.current) return

    const chart = createChart(chartContainerRef.current, {
      layout: {
        background: { type: 'solid', color: 'transparent' },
        textColor: '#9ca3af',
        fontSize: 10,
      },
      grid: {
        vertLines: { color: 'rgba(31, 41, 55, 0.4)' },
        horzLines: { color: 'rgba(31, 41, 55, 0.4)' },
      },
      timeScale: {
        timeVisible: true,
        secondsVisible: false,
        borderVisible: false,
      },
      rightPriceScale: {
        borderVisible: false,
      },
      width: chartContainerRef.current.clientWidth,
      height: 300,
    })

    const candlestickSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#10b981',
      downColor: '#ef4444',
      borderUpColor: '#10b981',
      borderDownColor: '#ef4444',
      wickUpColor: '#10b981',
      wickDownColor: '#ef4444',
    })

    // Mock data for the preview
    const data = []
    let basePrice = 69.00
    let time = Math.floor(Date.now() / 1000) - 100 * 3600
    for (let i = 0; i < 100; i++) {
      const open = basePrice + (Math.random() - 0.5) * 2
      const close = open + (Math.random() - 0.5) * 2
      const high = Math.max(open, close) + Math.random()
      const low = Math.min(open, close) - Math.random()
      data.push({ time: time + i * 3600, open, high, low, close })
      basePrice = close
    }
    
    candlestickSeries.setData(data)
    chartRef.current = chart

    const handleResize = () => {
      if (chartContainerRef.current && chartRef.current) {
        chartRef.current.applyOptions({
          width: chartContainerRef.current.clientWidth,
        })
      }
    }

    window.addEventListener('resize', handleResize)

    return () => {
      window.removeEventListener('resize', handleResize)
      if (chartRef.current) {
        chartRef.current.remove()
      }
    }
  }, [])

  return (
    <div className="glass p-6 rounded-2xl border border-primary-500/10">
      <h2 className="text-sm font-bold text-gray-400 uppercase tracking-widest mb-4">SOL/USDT 1H Overview</h2>
      <div ref={chartContainerRef} className="w-full h-[300px]" />
    </div>
  )
}
