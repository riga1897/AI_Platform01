export interface GenerateProductDescriptionRequest {
  name: string;
  brand?: string;
  model?: string;
  category?: string;
  characteristics?: string;
  language?: 'ru' | 'en';
}

export interface GenerateProductDescriptionResponse {
  description: string;
  provider: string;
  latency_ms: number;
}

export interface BulkGenerateProductDescriptionRequest {
  product_ids: number[];
  language?: 'ru' | 'en';
}

export interface BulkGenerateProductDescriptionResultItem {
  product_id: number;
  description: string;
  error: string | null;
}

export interface BulkGenerateProductDescriptionResponse {
  results: BulkGenerateProductDescriptionResultItem[];
  total: number;
  succeeded: number;
  failed: number;
  provider: string;
}
