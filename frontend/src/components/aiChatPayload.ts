/**
 * Собирает payload для `POST /api/v1/ai/chat/`.
 * Вынесено для unit-тестов и чтобы `AIChatWidget` оставался компактным.
 */

import type { AIChatContext } from './aiChatContext';

export interface ChatHistoryItem {
  role: 'user' | 'assistant';
  content: string;
}

export interface ChatPayload {
  message: string;
  history: ChatHistoryItem[];
  context?: AIChatContext;
  product_id?: number;
}

export function buildChatPayload(
  message: string,
  history: ChatHistoryItem[],
  context?: AIChatContext,
  productId?: number,
): ChatPayload {
  const payload: ChatPayload = {
    message,
    history: history.slice(-10),
  };
  if (context) payload.context = context;
  if (productId !== undefined) payload.product_id = productId;
  return payload;
}
