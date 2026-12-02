import React from 'react'

export default function TransactionActivityChart({ activity }) {
  const data = (activity && activity.daily) || []
  const max = data.reduce((m, d) => Math.max(m, d.count), 0) || 1
  return (
    <div className="activity-chart h-44 flex items-end gap-2 px-4">
      {data.map((d, index) => (
        <div key={d.day || d.date || index} className="flex-1 text-center">
          <div className="bar" style={{ height: `${Math.round((d.count / max) * 100)}%`, background: '#7c3aed' }} title={`${d.day}: ${d.count.toLocaleString()}`}></div>
          <div className="text-sm mt-2" title={d.day}>{d.day?.slice(5) || d.day}</div>
        </div>
      ))}
    </div>
  )
}
