import { FileText, Link2, TrendingUp, AlertCircle } from 'lucide-react'
import type { Stats } from '../App'

interface StatsPanelProps {
  stats: Stats | null
}

function StatCard({ icon: Icon, label, value, color, subValue }: {
  icon: typeof FileText
  label: string
  value: number | string
  color: string
  subValue?: string
}) {
  return (
    <div className="bg-ogmit-card rounded-xl p-6 border border-ogmit-border">
      <div className="flex items-center justify-between mb-4">
        <Icon className={`w-6 h-6 ${color}`} />
      </div>
      <div className="text-3xl font-bold text-white mb-1">{value}</div>
      <div className="text-sm text-ogmit-text-muted">{label}</div>
      {subValue && (
        <div className="text-xs text-ogmit-text-muted mt-2">{subValue}</div>
      )}
    </div>
  )
}

function BarChart({ data, label, color }: {
  data: Record<string, number>
  label: string
  color: string
}) {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]).slice(0, 10)
  const maxValue = Math.max(...entries.map(([, v]) => v), 1)

  return (
    <div className="bg-ogmit-card rounded-xl p-6 border border-ogmit-border">
      <h3 className="text-sm font-medium text-ogmit-text-muted mb-4">{label}</h3>
      {entries.length === 0 ? (
        <div className="text-center py-4 text-ogmit-text-muted">
          Pas de données
        </div>
      ) : (
        <div className="space-y-3">
          {entries.map(([key, value]) => (
            <div key={key}>
              <div className="flex items-center justify-between text-sm mb-1">
                <span className="text-ogmit-text truncate">{key}</span>
                <span className="text-ogmit-text-muted ml-2">{value}</span>
              </div>
              <div className="h-2 bg-ogmit-border rounded-full overflow-hidden">
                <div
                  className={`h-full ${color} rounded-full transition-all duration-500`}
                  style={{ width: `${(value / maxValue) * 100}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function ConfidencePieChart({ data }: { data: Record<string, number> }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0)
  if (total === 0) return null

  const colors: Record<string, string> = {
    'HIGH': '#22c55e',
    'MEDIUM': '#eab308',
    'LOW': '#ef4444',
    'MANUAL': '#3b82f6'
  }

  return (
    <div className="bg-ogmit-card rounded-xl p-6 border border-ogmit-border">
      <h3 className="text-sm font-medium text-ogmit-text-muted mb-4">Confiance des liaisons</h3>
      <div className="flex items-center gap-6">
        {/* Mini visualization */}
        <div className="flex gap-1">
          {Object.entries(data).map(([confidence, count]) => (
            <div
              key={confidence}
              className="h-24 rounded"
              style={{
                width: `${Math.max((count / total) * 120, 8)}px`,
                backgroundColor: colors[confidence] || '#64748b'
              }}
            />
          ))}
        </div>
        {/* Legend */}
        <div className="space-y-2">
          {Object.entries(data).map(([confidence, count]) => (
            <div key={confidence} className="flex items-center gap-2 text-sm">
              <div
                className="w-3 h-3 rounded"
                style={{ backgroundColor: colors[confidence] || '#64748b' }}
              />
              <span className="text-ogmit-text-muted">{confidence}</span>
              <span className="text-white font-medium">{count}</span>
              <span className="text-ogmit-text-muted">({Math.round((count / total) * 100)}%)</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

export default function StatsPanel({ stats }: StatsPanelProps) {
  if (!stats) {
    return (
      <div className="text-center py-12">
        <div className="animate-spin w-8 h-8 border-2 border-ogmit-accent border-t-transparent rounded-full mx-auto mb-4" />
        <p className="text-ogmit-text-muted">Chargement des statistiques...</p>
      </div>
    )
  }

  const linkRate = stats.total_notes > 0
    ? Math.round((stats.linked_notes / stats.total_notes) * 100)
    : 0

  return (
    <div className="space-y-6">
      {/* KPIs principaux */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          icon={FileText}
          label="Notes totales"
          value={stats.total_notes}
          color="text-amber-400"
        />
        <StatCard
          icon={Link2}
          label="Notes liées"
          value={stats.linked_notes}
          color="text-emerald-400"
          subValue={`${linkRate}% du total`}
        />
        <StatCard
          icon={AlertCircle}
          label="Non liées"
          value={stats.unlinked_notes}
          color="text-red-400"
          subValue="À traiter"
        />
        <StatCard
          icon={TrendingUp}
          label="Syncs récentes"
          value={stats.recent_syncs}
          color="text-blue-400"
          subValue="Dernières 24h"
        />
      </div>

      {/* Graphiques */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <BarChart
          data={stats.notes_by_operator}
          label="Notes par opérateur"
          color="bg-purple-500"
        />
        <BarChart
          data={stats.notes_by_day}
          label="Notes par jour"
          color="bg-emerald-500"
        />
      </div>

      {/* Confiance */}
      {Object.keys(stats.notes_by_confidence).length > 0 && (
        <ConfidencePieChart data={stats.notes_by_confidence} />
      )}

      {/* Aide */}
      <div className="bg-ogmit-card/50 rounded-xl p-6 border border-ogmit-border">
        <h3 className="text-sm font-medium text-ogmit-text mb-3">Légende des niveaux de confiance</h3>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded confidence-high text-xs">HIGH</span>
            <span className="text-ogmit-text-muted">Même fichier détecté</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded confidence-medium text-xs">MEDIUM</span>
            <span className="text-ogmit-text-muted">Même tâche/opérateur</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded confidence-low text-xs">LOW</span>
            <span className="text-ogmit-text-muted">Même jour seulement</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded bg-blue-900/50 text-blue-300 border border-blue-700 text-xs">MANUAL</span>
            <span className="text-ogmit-text-muted">Liaison manuelle</span>
          </div>
        </div>
      </div>
    </div>
  )
}
