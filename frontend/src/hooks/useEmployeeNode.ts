import { useEffect, useState } from 'react';
import api from '../api/client';

export interface ChildNode {
  id: number;
  name: string;
  node_type: string;
  hierarchy_level: number;
}

export interface EmployeeNodeInfo {
  nodeId: number | null;
  nodeName: string | null;
  nodeType: string | null;
  level: number | null;
  childNodes: ChildNode[];
  isOrphan: boolean;
  isL1: boolean;
  isL2: boolean;
  loading: boolean;
}

interface MeResponse {
  account_type: string;
  node: number | null;
  node_name: string | null;
  node_type: string | null;
  node_hierarchy_level: number | null;
}

interface NetworkNodeListResponse {
  results: ChildNode[];
  count: number;
}

export function useEmployeeNode(): EmployeeNodeInfo {
  const [info, setInfo] = useState<EmployeeNodeInfo>({
    nodeId: null,
    nodeName: null,
    nodeType: null,
    level: null,
    childNodes: [],
    isOrphan: true,
    isL1: false,
    isL2: false,
    loading: true,
  });

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const meRes = await api.get<MeResponse>('/api/v1/me/');
        const me = meRes.data;

        if (cancelled) return;

        const nodeId = me.node ?? null;
        const nodeType = me.node_type ?? null;
        const level = me.node_hierarchy_level ?? null;
        const nodeName = me.node_name ?? null;
        const isOrphan = nodeId === null;

        const isL1 = nodeType === 'RETAIL_NETWORK';
        const isL2 = nodeType === 'INDIVIDUAL_ENTREPRENEUR';

        let childNodes: ChildNode[] = [];

        if (isL1 && nodeId !== null) {
          try {
            const childRes = await api.get<NetworkNodeListResponse>(
              `/api/v1/network-nodes/?supplier=${nodeId}&page_size=200`,
            );
            if (!cancelled) {
              childNodes = childRes.data.results ?? [];
            }
          } catch {
            childNodes = [];
          }
        }

        if (!cancelled) {
          setInfo({
            nodeId,
            nodeName,
            nodeType,
            level,
            childNodes,
            isOrphan,
            isL1,
            isL2,
            loading: false,
          });
        }
      } catch {
        if (!cancelled) {
          setInfo((prev) => ({ ...prev, loading: false }));
        }
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, []);

  return info;
}
