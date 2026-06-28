import { createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode } from 'react';
import type { CartItem, ShopProduct } from './types';

const STORAGE_KEY = 'en_shop_cart_v1';

interface CartContextValue {
  items: CartItem[];
  count: number;
  total: number;
  currency: string;
  add: (product: ShopProduct, quantity?: number) => void;
  setQuantity: (productId: number, quantity: number) => void;
  remove: (productId: number) => void;
  clear: () => void;
}

const CartContext = createContext<CartContextValue | null>(null);

function loadInitial(): CartItem[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (it) =>
        it &&
        typeof it.productId === 'number' &&
        typeof it.quantity === 'number' &&
        it.quantity > 0 &&
        it.snapshot,
    );
  } catch {
    return [];
  }
}

export function CartProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<CartItem[]>(loadInitial);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    } catch {
      /* Квота или приватный режим: тихо игнорируем. */
    }
  }, [items]);

  const add = useCallback((product: ShopProduct, quantity = 1) => {
    if (quantity <= 0) return;
    setItems((prev) => {
      const existing = prev.find((it) => it.productId === product.id);
      if (existing) {
        return prev.map((it) =>
          it.productId === product.id ? { ...it, quantity: it.quantity + quantity } : it,
        );
      }
      return [
        ...prev,
        {
          productId: product.id,
          quantity,
          snapshot: {
            name: product.name,
            brand: product.brand,
            price: product.price,
            currency: product.currency,
            image_url: product.image_url,
          },
        },
      ];
    });
  }, []);

  const setQuantity = useCallback((productId: number, quantity: number) => {
    setItems((prev) => {
      if (quantity <= 0) {
        return prev.filter((it) => it.productId !== productId);
      }
      return prev.map((it) => (it.productId === productId ? { ...it, quantity } : it));
    });
  }, []);

  const remove = useCallback((productId: number) => {
    setItems((prev) => prev.filter((it) => it.productId !== productId));
  }, []);

  const clear = useCallback(() => setItems([]), []);

  const value = useMemo<CartContextValue>(() => {
    const count = items.reduce((acc, it) => acc + it.quantity, 0);
    const total = items.reduce(
      (acc, it) => acc + Number(it.snapshot.price) * it.quantity,
      0,
    );
    const currency = items[0]?.snapshot.currency || 'RUB';
    return { items, count, total, currency, add, setQuantity, remove, clear };
  }, [items, add, setQuantity, remove, clear]);

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart(): CartContextValue {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error('useCart must be used inside <CartProvider>');
  return ctx;
}

export function formatMoney(amount: number | string, currency: string): string {
  const symbols: Record<string, string> = { RUB: '₽', USD: '$', EUR: '€' };
  const symbol = symbols[currency] || currency;
  const n = typeof amount === 'string' ? Number(amount) : amount;
  return `${n.toLocaleString('ru-RU', { maximumFractionDigits: 2 })} ${symbol}`;
}
