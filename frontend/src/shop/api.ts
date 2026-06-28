import api from '../api/client';
import type {
  CheckoutPayload,
  ShopCategory,
  ShopOrder,
  ShopProduct,
  ShopProductsPage,
} from './types';

export interface ProductFilters {
  category?: number | null;
  search?: string;
  inStock?: boolean;
  page?: number;
  pageSize?: number;
}

export async function listCategories(): Promise<ShopCategory[]> {
  const r = await api.get<ShopCategory[]>('/api/v1/shop/categories/');
  return r.data;
}

export async function listProducts(filters: ProductFilters = {}): Promise<ShopProductsPage> {
  const params: Record<string, string | number> = {};
  if (filters.category) params.category = filters.category;
  if (filters.search && filters.search.trim()) params.search = filters.search.trim();
  if (filters.inStock) params.in_stock = '1';
  if (filters.page) params.page = filters.page;
  if (filters.pageSize) params.page_size = filters.pageSize;
  const r = await api.get<ShopProductsPage>('/api/v1/shop/products/', { params });
  return r.data;
}

export async function getProduct(id: number): Promise<ShopProduct> {
  const r = await api.get<ShopProduct>(`/api/v1/shop/products/${id}/`);
  return r.data;
}

export async function checkout(payload: CheckoutPayload): Promise<ShopOrder[]> {
  const r = await api.post<ShopOrder[]>('/api/v1/shop/checkout/', payload);
  return r.data;
}

export async function listMyOrders(): Promise<ShopOrder[]> {
  const r = await api.get<ShopOrder[]>('/api/v1/shop/orders/');
  return r.data;
}

export async function payOrder(orderId: number): Promise<ShopOrder> {
  const r = await api.post<ShopOrder>(`/api/v1/shop/orders/${orderId}/pay/`);
  return r.data;
}

export async function addToWishlist(product: ShopProduct): Promise<void> {
  await api.post('/api/v1/wishlist/items/', {
    name: product.name,
    product: product.id,
    price: product.price,
  });
}
