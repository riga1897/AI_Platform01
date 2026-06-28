import { useLocation } from 'react-router-dom';
import AIChatWidget from './AIChatWidget';
import { pathnameToContext } from './aiChatContext';
import { useProductPage } from '../shop/ProductPageContext';

export function AIChatWidgetWithProduct({ context }: { context: ReturnType<typeof pathnameToContext> }) {
  const { currentProduct } = useProductPage();
  const location = useLocation();
  const urlProductId = (() => {
    const m = location.pathname.match(/^\/shop\/products\/(\d+)/);
    return m ? Number(m[1]) : null;
  })();
  const effectiveProductId = currentProduct?.id ?? urlProductId;
  return <AIChatWidget context={context} product={currentProduct} productId={effectiveProductId} />;
}

export default AIChatWidgetWithProduct;
