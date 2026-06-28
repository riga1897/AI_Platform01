import api from './client';

export interface SBPInitPayload {
  order_id?: number | null;
  amount: number;
  currency?: string;
  description?: string;
}

export interface SBPInitResponse {
  attempt_id: string;
  qr_url: string;
  amount: string;
  currency: string;
  provider: string;
  test_mode: boolean;
}

export interface SBPStatusResponse {
  attempt_id: string;
  status: 'PENDING' | 'COMPLETED' | 'FAILED' | 'NOT_FOUND';
  provider: string;
  test_mode: boolean;
  message: string;
  test_banner: string;
}

export async function initSBPPayment(payload: SBPInitPayload): Promise<SBPInitResponse> {
  const r = await api.post<SBPInitResponse>('/api/v1/payments/sbp/init/', payload);
  return r.data;
}

export async function confirmSBPPayment(attemptId: string): Promise<SBPStatusResponse> {
  const r = await api.post<SBPStatusResponse>(`/api/v1/payments/sbp/${attemptId}/confirm/`);
  return r.data;
}

export async function getSBPStatus(attemptId: string): Promise<SBPStatusResponse> {
  const r = await api.get<SBPStatusResponse>(`/api/v1/payments/sbp/${attemptId}/status/`);
  return r.data;
}
