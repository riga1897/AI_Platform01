import { describe, it, expect } from 'vitest';
import { buildChatPayload } from '../components/aiChatPayload';

describe('buildChatPayload', () => {
  it('omits context when not provided (backwards compat)', () => {
    const p = buildChatPayload('hi', []);
    expect(p).toEqual({ message: 'hi', history: [] });
    expect('context' in p).toBe(false);
  });

  it('attaches context when provided', () => {
    const p = buildChatPayload('hi', [], 'rfq');
    expect(p.context).toBe('rfq');
  });

  it('truncates history to last 10 items', () => {
    const history = Array.from({ length: 15 }, (_, i) => ({
      role: 'user' as const,
      content: `m${i}`,
    }));
    const p = buildChatPayload('now', history, 'shop');
    expect(p.history).toHaveLength(10);
    expect(p.history[0].content).toBe('m5');
    expect(p.history[9].content).toBe('m14');
  });
});
