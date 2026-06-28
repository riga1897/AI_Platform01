import { useState, useMemo } from 'react';
import type { SupplierChainNode } from '../components/network/NodeBadge';

interface NetworkNode {
  id: number;
  name: string;
  node_type: string;
  hierarchy_level: number;
  supplier: number | null;
  supplier_name: string | null;
  supplier_chain: SupplierChainNode[];
  debt: string;
}

interface MapViewProps {
  nodes: NetworkNode[];
  selectedId: number | null;
  onSelect: (id: number) => void;
}

const NODE_W = 148;
const NODE_H = 46;
const H_GAP = 24;
const V_GAP = 110;
const PAD_X = 56;
const PAD_Y = 56;

const TYPE_FILL: Record<string, { fill: string; stroke: string; text: string }> = {
  FACTORY: { fill: '#eef2ff', stroke: '#6366f1', text: '#3730a3' },
  RETAIL_NETWORK: { fill: '#ecfeff', stroke: '#0891b2', text: '#0e7490' },
  INDIVIDUAL_ENTREPRENEUR: { fill: '#fefce8', stroke: '#ca8a04', text: '#92400e' },
};

function truncate(s: string, max: number): string {
  return s.length > max ? s.slice(0, max - 1) + '…' : s;
}

function collectAncestorIds(nodeMap: Map<number, NetworkNode>, id: number): Set<number> {
  const result = new Set<number>();
  let cur = nodeMap.get(id);
  while (cur && cur.supplier != null) {
    result.add(cur.supplier);
    cur = nodeMap.get(cur.supplier);
  }
  return result;
}

function collectDescendantIds(nodes: NetworkNode[], id: number): Set<number> {
  const result = new Set<number>();
  const queue = [id];
  while (queue.length) {
    const cur = queue.shift()!;
    nodes.forEach((n) => {
      if (n.supplier === cur && !result.has(n.id)) {
        result.add(n.id);
        queue.push(n.id);
      }
    });
  }
  return result;
}

export default function MapView({ nodes, selectedId, onSelect }: MapViewProps) {
  const [hoveredId, setHoveredId] = useState<number | null>(null);

  const nodeMap = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);

  const levels = useMemo(() => {
    const map = new Map<number, NetworkNode[]>();
    nodes.forEach((n) => {
      if (!map.has(n.hierarchy_level)) map.set(n.hierarchy_level, []);
      map.get(n.hierarchy_level)!.push(n);
    });
    map.forEach((arr) => arr.sort((a, b) => a.name.localeCompare(b.name)));
    return map;
  }, [nodes]);

  const positions = useMemo(() => {
    const pos = new Map<number, { x: number; y: number }>();
    const sortedLevels = Array.from(levels.keys()).sort((a, b) => a - b);
    const maxRowWidth = Math.max(
      ...sortedLevels.map((l) => {
        const count = levels.get(l)!.length;
        return count * NODE_W + (count - 1) * H_GAP;
      }),
    );
    const svgWidth = maxRowWidth + PAD_X * 2;
    sortedLevels.forEach((level, li) => {
      const row = levels.get(level)!;
      const rowWidth = row.length * NODE_W + (row.length - 1) * H_GAP;
      const startX = (svgWidth - rowWidth) / 2;
      row.forEach((n, i) => {
        pos.set(n.id, {
          x: startX + i * (NODE_W + H_GAP),
          y: PAD_Y + li * (NODE_H + V_GAP),
        });
      });
    });
    return pos;
  }, [levels]);

  const svgWidth = useMemo(() => {
    const sortedLevels = Array.from(levels.keys()).sort((a, b) => a - b);
    const maxRowWidth = Math.max(
      ...sortedLevels.map((l) => {
        const count = levels.get(l)!.length;
        return count * NODE_W + (count - 1) * H_GAP;
      }),
    );
    return maxRowWidth + PAD_X * 2;
  }, [levels]);

  const svgHeight = useMemo(() => {
    const numLevels = levels.size;
    return PAD_Y * 2 + numLevels * NODE_H + Math.max(0, numLevels - 1) * V_GAP;
  }, [levels]);

  const highlightedIds = useMemo<Set<number>>(() => {
    const focusId = hoveredId ?? selectedId;
    if (focusId == null) return new Set();
    const ancestors = collectAncestorIds(nodeMap, focusId);
    const descendants = collectDescendantIds(nodes, focusId);
    return new Set([focusId, ...ancestors, ...descendants]);
  }, [hoveredId, selectedId, nodeMap, nodes]);

  const edges = useMemo(() => {
    const result: Array<{ from: number; to: number }> = [];
    nodes.forEach((n) => {
      if (n.supplier != null && positions.has(n.id) && positions.has(n.supplier)) {
        result.push({ from: n.supplier, to: n.id });
      }
    });
    return result;
  }, [nodes, positions]);

  if (nodes.length === 0) {
    return (
      <div style={{ textAlign: 'center', padding: '60px 0', color: '#94a3b8', fontSize: 14 }}>
        В сети ещё нет узлов
      </div>
    );
  }

  const isAnyHighlighted = highlightedIds.size > 0;

  return (
    <div style={{ overflowX: 'auto', overflowY: 'auto', maxHeight: 'calc(100vh - 260px)' }}>
      <svg
        width={svgWidth}
        height={svgHeight}
        style={{ display: 'block', minWidth: svgWidth }}
        aria-label="Карта сети поставщиков"
      >
        <defs>
          <marker
            id="arrowhead"
            markerWidth="8"
            markerHeight="8"
            refX="6"
            refY="3"
            orient="auto"
          >
            <path d="M0,0 L0,6 L8,3 z" fill="#94a3b8" />
          </marker>
          <marker
            id="arrowhead-highlight"
            markerWidth="8"
            markerHeight="8"
            refX="6"
            refY="3"
            orient="auto"
          >
            <path d="M0,0 L0,6 L8,3 z" fill="#2563eb" />
          </marker>
        </defs>

        {/* Edges */}
        {edges.map(({ from, to }) => {
          const pFrom = positions.get(from)!;
          const pTo = positions.get(to)!;
          const x1 = pFrom.x + NODE_W / 2;
          const y1 = pFrom.y + NODE_H;
          const x2 = pTo.x + NODE_W / 2;
          const y2 = pTo.y;
          const cy1 = y1 + (y2 - y1) * 0.45;
          const cy2 = y2 - (y2 - y1) * 0.45;
          const isHot =
            isAnyHighlighted && highlightedIds.has(from) && highlightedIds.has(to);
          const isDim = isAnyHighlighted && !isHot;
          return (
            <path
              key={`${from}-${to}`}
              d={`M${x1},${y1} C${x1},${cy1} ${x2},${cy2} ${x2},${y2}`}
              fill="none"
              stroke={isHot ? '#2563eb' : '#cbd5e1'}
              strokeWidth={isHot ? 2.5 : 1.5}
              opacity={isDim ? 0.2 : 1}
              markerEnd={isHot ? 'url(#arrowhead-highlight)' : 'url(#arrowhead)'}
              style={{ transition: 'stroke 0.15s, opacity 0.15s' }}
            />
          );
        })}

        {/* Nodes */}
        {nodes.map((node) => {
          const pos = positions.get(node.id);
          if (!pos) return null;
          const colors = TYPE_FILL[node.node_type] ?? { fill: '#f8fafc', stroke: '#94a3b8', text: '#475569' };
          const isSelected = selectedId === node.id;
          const isHovered = hoveredId === node.id;
          const isHighlighted = highlightedIds.has(node.id);
          const isDimmed = isAnyHighlighted && !isHighlighted;
          const hasDebt = parseFloat(node.debt) > 0;

          return (
            <g
              key={node.id}
              transform={`translate(${pos.x},${pos.y})`}
              style={{ cursor: 'pointer' }}
              onMouseEnter={() => setHoveredId(node.id)}
              onMouseLeave={() => setHoveredId(null)}
              onClick={() => onSelect(node.id)}
              role="button"
              aria-label={node.name}
              data-testid={`map-node-${node.id}`}
            >
              <rect
                width={NODE_W}
                height={NODE_H}
                rx={9}
                fill={isSelected ? '#eff6ff' : colors.fill}
                stroke={isSelected ? '#2563eb' : isHighlighted && !isDimmed ? colors.stroke : '#e2e8f0'}
                strokeWidth={isSelected ? 2.5 : isHovered ? 2 : 1.5}
                opacity={isDimmed ? 0.35 : 1}
                style={{ transition: 'opacity 0.15s, stroke 0.15s, stroke-width 0.1s' }}
              />
              {hasDebt && (
                <circle
                  cx={NODE_W - 10}
                  cy={10}
                  r={5}
                  fill="#dc2626"
                  opacity={isDimmed ? 0.35 : 1}
                >
                  <title>Есть задолженность</title>
                </circle>
              )}
              <text
                x={NODE_W / 2}
                y={NODE_H / 2 - 5}
                textAnchor="middle"
                dominantBaseline="middle"
                fontSize={11}
                fontWeight={600}
                fill={isDimmed ? '#94a3b8' : colors.text}
                style={{ userSelect: 'none', pointerEvents: 'none', transition: 'fill 0.15s' }}
              >
                {truncate(node.name, 16)}
              </text>
              <text
                x={NODE_W / 2}
                y={NODE_H / 2 + 10}
                textAnchor="middle"
                dominantBaseline="middle"
                fontSize={9}
                fill={isDimmed ? '#cbd5e1' : '#94a3b8'}
                style={{ userSelect: 'none', pointerEvents: 'none' }}
              >
                {node.node_type === 'FACTORY'
                  ? 'Завод'
                  : node.node_type === 'RETAIL_NETWORK'
                  ? 'Розничная сеть'
                  : node.node_type === 'INDIVIDUAL_ENTREPRENEUR'
                  ? 'ИП'
                  : node.node_type}{' '}
                · L{node.hierarchy_level}
              </text>
            </g>
          );
        })}
      </svg>
      <div style={{ fontSize: 11, color: '#94a3b8', textAlign: 'center', paddingBottom: 8 }}>
        Наведите курсор на узел, чтобы подсветить цепочку поставки · красный кружок — задолженность
      </div>
    </div>
  );
}
