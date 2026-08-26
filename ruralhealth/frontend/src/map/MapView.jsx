import React, { useMemo } from 'react'
import { MapContainer, TileLayer, CircleMarker, Polyline, Tooltip, Popup } from 'react-leaflet'

const NODE_COLORS = {
  VILLAGE: '#66a3ff',
  HOSPITAL: '#ff6b6b',
  CLINIC: '#ffb066',
  PHARMACY: '#66ffcc',
  JUNCTION: '#5a6478',
}
const NODE_RADIUS = {
  VILLAGE: 7, HOSPITAL: 9, CLINIC: 7, PHARMACY: 6, JUNCTION: 3,
}

export default function MapView({ graph, state, selectedRequest }) {
  const nodesById = useMemo(() => {
    const m = {}
    ;(graph?.nodes || []).forEach(n => { m[n.id] = n })
    return m
  }, [graph])

  const center = graph?.nodes?.length
    ? [graph.nodes[0].lat, graph.nodes[0].lon]
    : [21.15, 79.10]

  const roadStatusById = useMemo(() => {
    const m = {}
    ;(state?.roads || []).forEach(r => { m[r.road_id] = r.status })
    return m
  }, [state])

  const activeRoutes = useMemo(() => {
    const dispatches = state?.active_dispatches || {}
    return Object.values(dispatches).map(d => {
      const pickup = (d.pickup_route || []).map(id => nodesById[id]).filter(Boolean)
      const toHosp = (d.hospital_route || []).map(id => nodesById[id]).filter(Boolean)
      return { id: d.request_id, pickup, toHosp, eta: d.eta_minutes }
    })
  }, [state, nodesById])

  return (
    <MapContainer center={center} zoom={10} style={{ height: '100%', width: '100%', borderRadius: 10 }}>
      <TileLayer
        url="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png"
        attribution='&copy; OpenStreetMap &copy; CARTO'
      />

      {(graph?.roads || []).map(r => {
        const from = nodesById[r.from]
        const to = nodesById[r.to]
        if (!from || !to) return null
        const status = roadStatusById[r.road_id] || r.status
        const closed = status === 'CLOSED'
        return (
          <Polyline
            key={r.road_id}
            positions={[[from.lat, from.lon], [to.lat, to.lon]]}
            pathOptions={{
              color: closed ? '#e14b4b' : '#94a3b8',
              weight: closed ? 3 : 2,
              dashArray: closed ? '6 6' : null,
              opacity: closed ? 0.9 : 0.6,
            }}
          >
            <Tooltip sticky>
              {r.road_id}: {r.distance_km.toFixed(1)}km, {r.base_time_min}min, {status}
            </Tooltip>
          </Polyline>
        )
      })}

      {activeRoutes.map(rt => (
        <React.Fragment key={rt.id}>
          {rt.pickup.length > 1 && (
            <Polyline
              positions={rt.pickup.map(n => [n.lat, n.lon])}
              pathOptions={{ color: '#66a3ff', weight: 4, opacity: 0.9 }}
            />
          )}
          {rt.toHosp.length > 1 && (
            <Polyline
              positions={rt.toHosp.map(n => [n.lat, n.lon])}
              pathOptions={{ color: '#66ffcc', weight: 4, opacity: 0.9 }}
            />
          )}
        </React.Fragment>
      ))}

      {(graph?.nodes || []).map(n => (
        <CircleMarker
          key={n.id}
          center={[n.lat, n.lon]}
          radius={NODE_RADIUS[n.type] || 5}
          pathOptions={{
            color: NODE_COLORS[n.type] || '#888',
            fillColor: NODE_COLORS[n.type] || '#888',
            fillOpacity: 0.85,
            weight: 1,
          }}
        >
          <Popup>
            <strong>{n.name}</strong><br />
            type: {n.type}<br />
            id: {n.id}
          </Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  )
}
