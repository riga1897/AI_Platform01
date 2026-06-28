export interface ShopCategory {
  id: number;
  name: string;
  slug: string;
  description: string;
  parent: number | null;
  children_count: number;
}

export interface ShopProduct {
  id: number;
  name: string;
  model: string;
  sku: string | null;
  brand: string;
  category: number | null;
  category_name: string | null;
  description: string;
  price: string;
  currency: string;
  price_display: string;
  stock: number;
  image_url: string;
  release_date: string;
  network_node: number;
}

export interface ShopProductsPage {
  count: number;
  next: string | null;
  previous: string | null;
  results: ShopProduct[];
}

export interface OrderItem {
  id: number;
  product: number;
  product_name: string;
  quantity: number;
  unit_price: string;
  line_total: string;
}

export interface ShopOrder {
  id: number;
  buyer: number | null;
  seller_node: number;
  seller_node_name: string;
  status: 'PENDING' | 'CONFIRMED' | 'SHIPPED' | 'DELIVERED' | 'CANCELLED' | 'PAID_TEST';
  status_display: string;
  total_amount: string;
  currency: string;
  note: string;
  items: OrderItem[];
  created_at: string;
  updated_at: string;
}

export interface CartItem {
  productId: number;
  quantity: number;
  snapshot: {
    name: string;
    brand: string;
    price: string;
    currency: string;
    image_url: string;
  };
}

export interface CheckoutPayload {
  items: { product_id: number; quantity: number }[];
  note?: string;
}
