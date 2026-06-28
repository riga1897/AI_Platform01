import { createContext, useContext, useState } from 'react';
import type { ShopProduct } from './types';

interface ProductPageContextValue {
  currentProduct: ShopProduct | null;
  setCurrentProduct: (product: ShopProduct | null) => void;
}

const ProductPageContext = createContext<ProductPageContextValue>({
  currentProduct: null,
  setCurrentProduct: () => {},
});

export function ProductPageProvider({ children }: { children: React.ReactNode }) {
  const [currentProduct, setCurrentProduct] = useState<ShopProduct | null>(null);
  return (
    <ProductPageContext.Provider value={{ currentProduct, setCurrentProduct }}>
      {children}
    </ProductPageContext.Provider>
  );
}

export function useProductPage() {
  return useContext(ProductPageContext);
}
