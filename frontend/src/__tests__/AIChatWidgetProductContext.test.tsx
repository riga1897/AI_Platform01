import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';

(Element.prototype as any).scrollIntoView = vi.fn();

afterEach(() => cleanup());

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const mockApiPost = vi.fn();
const mockApiGet = vi.fn();

vi.mock('../api/client', () => ({
  default: {
    get: (...args: unknown[]) => mockApiGet(...args),
    post: (...args: unknown[]) => mockApiPost(...args),
  },
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ user: null, logout: vi.fn() }),
}));

vi.mock('../shop/CartContext', () => ({
  useCart: () => ({ count: 0 }),
}));

vi.mock('../components/aiChatContext', () => ({
  pathnameToContext: () => 'shop' as const,
  getChatPresentation: () => ({
    title: 'Product',
    greeting: 'Привет!',
    placeholder: 'например, нужен комплект для открытия кофейни',
  }),
}));

const mockUseProductPage = vi.fn();
vi.mock('../shop/ProductPageContext', () => ({
  useProductPage: () => mockUseProductPage(),
  ProductPageProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

import { AIChatWidgetWithProduct } from '../components/AIChatWidgetWithProduct';
import AIChatWidget from '../components/AIChatWidget';

const OK_RESPONSE = { data: { answer: 'ok', products: [] } };

function renderInRoute(urlPattern: string, initialPath: string) {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <Routes>
        <Route path={urlPattern} element={<AIChatWidgetWithProduct context="shop" />} />
      </Routes>
    </MemoryRouter>,
  );
}

async function openChatAndSend(message: string) {
  fireEvent.click(screen.getByLabelText(/Открыть чат/i));
  const textarea = screen.getByPlaceholderText(/кофейни|задачу|закуп/i);
  fireEvent.change(textarea, { target: { value: message } });
  fireEvent.click(screen.getByLabelText(/Отправить/i));
  await waitFor(() => expect(mockApiPost).toHaveBeenCalled());
}

describe('AIChatWidgetWithProduct — productId derived from URL', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockApiPost.mockResolvedValue(OK_RESPONSE);
    mockApiGet.mockResolvedValue({ data: { enabled: true } });
  });

  it('passes productId from URL when currentProduct is null', async () => {
    mockUseProductPage.mockReturnValue({ currentProduct: null, setCurrentProduct: vi.fn() });

    renderInRoute('/shop/products/:id', '/shop/products/42');
    await openChatAndSend('Расскажи о товаре');

    const payload = mockApiPost.mock.calls[0][1];
    expect(payload.product_id).toBe(42);
  });

  it('omits product_id when URL has no product segment', async () => {
    mockUseProductPage.mockReturnValue({ currentProduct: null, setCurrentProduct: vi.fn() });

    render(
      <MemoryRouter initialEntries={['/shop']}>
        <Routes>
          <Route path="/shop" element={<AIChatWidgetWithProduct context="shop" />} />
        </Routes>
      </MemoryRouter>,
    );
    await openChatAndSend('Привет');

    const payload = mockApiPost.mock.calls[0][1];
    expect(payload.product_id).toBeUndefined();
  });

  it('prefers currentProduct.id over URL product id', async () => {
    mockUseProductPage.mockReturnValue({
      currentProduct: {
        id: 99,
        name: 'Loaded Product',
        price: '1000',
        currency: 'RUB',
        stock: 10,
        brand: 'Brand',
        category: 'Cat',
        description: 'Desc',
      },
      setCurrentProduct: vi.fn(),
    });

    renderInRoute('/shop/products/:id', '/shop/products/42');
    await openChatAndSend('Вопрос');

    const payload = mockApiPost.mock.calls[0][1];
    expect(payload.product_id).toBe(99);
  });
});

describe('AIChatWidget — productIdProp fallback when product is null', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockApiPost.mockResolvedValue(OK_RESPONSE);
    mockApiGet.mockResolvedValue({ data: { enabled: true } });
  });

  it('includes product_id in payload when productId prop is provided and product is null', async () => {
    render(
      <MemoryRouter>
        <AIChatWidget context="shop" product={null} productId={55} />
      </MemoryRouter>,
    );
    await openChatAndSend('Вопрос о товаре');

    const payload = mockApiPost.mock.calls[0][1];
    expect(payload.product_id).toBe(55);
    expect(payload.message).toBe('Вопрос о товаре');
  });

  it('omits product_id when both product and productId are absent', async () => {
    render(
      <MemoryRouter>
        <AIChatWidget context="shop" />
      </MemoryRouter>,
    );
    await openChatAndSend('Общий вопрос');

    const payload = mockApiPost.mock.calls[0][1];
    expect(payload.product_id).toBeUndefined();
  });

  it('product.id takes priority over productId prop', async () => {
    const product = {
      id: 77,
      name: 'Test Product',
      price: '500',
      currency: 'RUB',
      stock: 3,
      brand: 'Brand',
      category: 'Cat',
      description: 'Desc',
    } as any;

    render(
      <MemoryRouter>
        <AIChatWidget context="shop" product={product} productId={55} />
      </MemoryRouter>,
    );
    await openChatAndSend('Вопрос');

    const payload = mockApiPost.mock.calls[0][1];
    expect(payload.product_id).toBe(77);
  });
});
