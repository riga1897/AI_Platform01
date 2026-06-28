import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AIChatWidget from '../components/AIChatWidget';

(Element.prototype as any).scrollIntoView = vi.fn();

afterEach(() => cleanup());

const mockPost = vi.fn();
const mockGet = vi.fn();

vi.mock('../api/client', () => ({
  default: {
    post: (...args: unknown[]) => mockPost(...args),
    get: (...args: unknown[]) => mockGet(...args),
  },
}));
vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const PRODUCTS = [
  {
    id: 1,
    name: 'Смартфон X Pro',
    price: '29990.00',
    currency: 'RUB',
    stock: 5,
    brand: 'TechBrand',
    category: 'Смартфоны',
    description: 'Флагман 2024 года',
  },
  {
    id: 2,
    name: 'Ноутбук Y',
    price: '79990.00',
    currency: 'RUB',
    stock: 2,
    brand: 'LaptopCo',
    category: 'Ноутбуки',
    description: 'Мощный рабочий ноутбук',
  },
];

describe('AIChatWidget — product cards', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockGet.mockResolvedValue({ data: [] });
  });

  it('renders product cards when response contains products[]', async () => {
    mockPost.mockResolvedValue({
      data: {
        answer: 'Вот подходящие товары:',
        reply: 'Вот подходящие товары:',
        products: PRODUCTS,
        session_id: 'aaaa-bbbb-cccc',
        provider: 'openai_compatible',
        latency_ms: 100,
      },
    });

    render(<MemoryRouter><AIChatWidget context="shop" /></MemoryRouter>);
    fireEvent.click(screen.getByLabelText(/Открыть чат/i));

    const textarea = screen.getByPlaceholderText(/кофейни|задачу|закуп/i);
    fireEvent.change(textarea, { target: { value: 'Смартфон' } });
    fireEvent.click(screen.getByLabelText(/Отправить/i));

    await waitFor(() =>
      expect(screen.getByTestId('product-cards')).toBeInTheDocument()
    );
    expect(screen.getByTestId('product-card-1')).toBeInTheDocument();
    expect(screen.getByTestId('product-card-2')).toBeInTheDocument();
    expect(screen.getByText('Смартфон X Pro')).toBeInTheDocument();
    expect(screen.getByText('Ноутбук Y')).toBeInTheDocument();
    expect(screen.getByTestId('product-card-link-1')).toBeInTheDocument();
    expect(screen.getByTestId('product-card-link-2')).toBeInTheDocument();
    expect(screen.getByTestId('product-card-link-1').getAttribute('href')).toBe('/shop/products/1');
    expect(screen.getByTestId('product-card-link-2').getAttribute('href')).toBe('/shop/products/2');
  });

  it('does NOT render product-cards block when products[] is empty', async () => {
    mockPost.mockResolvedValue({
      data: {
        answer: 'Ничего не нашли.',
        reply: 'Ничего не нашли.',
        products: [],
        session_id: 'dddd-eeee-ffff',
        provider: 'openai_compatible',
        latency_ms: 80,
      },
    });

    render(<MemoryRouter><AIChatWidget context="shop" /></MemoryRouter>);
    fireEvent.click(screen.getByLabelText(/Открыть чат/i));

    const textarea = screen.getByPlaceholderText(/кофейни|задачу|закуп/i);
    fireEvent.change(textarea, { target: { value: 'Что-то несуществующее' } });
    fireEvent.click(screen.getByLabelText(/Отправить/i));

    await waitFor(() =>
      expect(screen.getByText('Ничего не нашли.')).toBeInTheDocument()
    );
    expect(screen.queryByTestId('product-cards')).not.toBeInTheDocument();
  });

  it('uses session_id from response for next request', async () => {
    const SESSION_ID = 'session-uuid-test-123';
    mockPost.mockResolvedValue({
      data: {
        answer: 'Первый ответ',
        products: [],
        session_id: SESSION_ID,
        provider: 'openai_compatible',
        latency_ms: 50,
      },
    });

    render(<MemoryRouter><AIChatWidget context="shop" /></MemoryRouter>);
    fireEvent.click(screen.getByLabelText(/Открыть чат/i));

    const textarea = screen.getByPlaceholderText(/кофейни|задачу|закуп/i);
    fireEvent.change(textarea, { target: { value: 'Первый вопрос' } });
    fireEvent.click(screen.getByLabelText(/Отправить/i));

    await waitFor(() => expect(screen.getByText('Первый ответ')).toBeInTheDocument());

    mockPost.mockResolvedValue({
      data: {
        answer: 'Второй ответ',
        products: [],
        session_id: SESSION_ID,
        provider: 'openai_compatible',
        latency_ms: 50,
      },
    });

    fireEvent.change(textarea, { target: { value: 'Второй вопрос' } });
    fireEvent.click(screen.getByLabelText(/Отправить/i));

    await waitFor(() => expect(screen.getByText('Второй ответ')).toBeInTheDocument());

    const secondCallPayload = mockPost.mock.calls[1][1];
    expect(secondCallPayload).toMatchObject({ session_id: SESSION_ID });
  });
});
