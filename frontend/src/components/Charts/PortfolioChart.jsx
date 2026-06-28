import { useEffect, useRef } from 'react'
import { createChart, AreaSeries } from 'lightweight-charts'
import { Activity } from 'lucide-react'

export default function PortfolioChart({ historyData }) {
  const chartContainerRef = useRef()
  const chartRef = useRef(null)

  useEffect(() => {
    if (!chartContainerRef.current) return
    if (!historyData || historyData.length === 0) return

    // Transform data for lightweight charts
    const chartData = historyData.map(d => ({
      // lightweight-charts needs Unix timestamp in seconds
      time: Math.floor(d.time / 1000), 
      value: d.value
    })).sort((a, b) => a.time - b.time)

    // Deduplicate by time (lightweight charts errors if duplicate times exist)
    const uniqueData = []
    const seenTimes = new Set()
    for (const item of chartData) {
      if (!seenTimes.has(item.time)) {
        seenTimes.add(item.time)
        uniqueData.push(item)
      }
    }

    if (uniqueData.length === 0) return

    const chart = createChart(chartContainerRef.current, {
      layout: {
        background: { type: 'solid', color: 'transparent' },
        textColor: '#9ca3af',
      },
      grid: {
        vertLines: { color: 'rgba(255, 255, 255, 0.05)' },
        horzLines: { color: 'rgba(255, 255, 255, 0.05)' },
      },
      rightPriceScale: {
        borderVisible: false,
      },
      timeScale: {
        borderVisible: false,
        timeVisible: true,
        secondsVisible: false,
      },
      crosshair: {
        vertLine: {
          color: 'rgba(99, 102, 241, 0.5)',
          width: 1,
          style: 3,
        },
        horzLine: {
          color: 'rgba(99, 102, 241, 0.5)',
          width: 1,
          style: 3,
        },
      },
      handleScroll: {
        mouseWheel: false,
        pressedMouseMove: false,
      },
      handleScale: {
        axisPressedMouseMove: false,
        mouseWheel: false,
        pinch: false,
      },
      width: chartContainerRef.current.clientWidth,
      height: 250,
    })

    const areaSeries = chart.addSeries(AreaSeries, {
      lineColor: '#6366f1',
      topColor: 'rgba(99, 102, 241, 0.4)',
      bottomColor: 'rgba(99, 102, 241, 0.0)',
      lineWidth: 2,
    })

    areaSeries.setData(uniqueData)
    chart.timeScale().fitContent()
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
  }, [historyData])

  return (
    <div className="glass p-6 rounded-2xl border border-primary-500/10 mb-6">
      <h2 className="text-sm font-bold text-primary-400 uppercase tracking-widest mb-4 flex items-center gap-2">
        <Activity size={16} /> Global Portfolio Value
      </h2>
      <div ref={chartContainerRef} className="w-full h-[250px]" />
    </div>
  )
}
