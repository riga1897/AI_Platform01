import { useMemo, useRef, useState } from 'react';
import type { ChangeEvent } from 'react';
import type { ProductFront } from './productFrontData';
import { ensureDemoDocumentForProduct, parseDemoDocument } from './demoDocumentImport';
import type { ProductDemoDocument } from './demoDocumentImport';

const DEMO_DOCUMENT_PATHS: Record<string, string> = {
  shop: 'demo-documents/shop-manual-sync.json',
  payguard: 'demo-documents/payguard-manual-sync.json',
  xref: 'demo-documents/xref-manual-sync.json',
  profitguard: 'demo-documents/profitguard-manual-sync.json',
};

export function publicAssetUrl(path: string | undefined) {
  if (!path) return undefined;
  if (/^(https?:|data:|blob:)/i.test(path)) return path;
  const base = import.meta.env.BASE_URL || '/';
  const cleanBase = base.endsWith('/') ? base : `${base}/`;
  const cleanPath = path.startsWith('/') ? path.slice(1) : path;
  return `${cleanBase}${cleanPath}`;
}

export function useProductDocumentImport(productId: string, baseProduct: ProductFront, onReset?: () => void) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [document, setDocument] = useState<ProductDemoDocument | null>(null);
  const [loadedDocumentName, setLoadedDocumentName] = useState('');
  const [error, setError] = useState('');

  const product = useMemo<ProductFront>(() => {
    if (!document) return baseProduct;
    return {
      ...baseProduct,
      inputSummary: document.inputSummary,
      metrics: document.metrics,
      actions: document.actions,
    };
  }, [baseProduct, document]);

  const handleChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = '';
    if (!file) return;

    try {
      const nextDocument = await parseDemoDocument(file);
      ensureDemoDocumentForProduct(nextDocument, productId);
      setDocument(nextDocument);
      setLoadedDocumentName(nextDocument.documentTitle || file.name);
      setError('');
    } catch (nextError) {
      setError(nextError instanceof Error ? nextError.message : 'Не удалось загрузить документ.');
    }
  };

  return {
    product,
    detailsPayload: document?.details ?? null,
    isDocumentImported: Boolean(document),
    loadedDocumentName,
    error,
    exampleUrl: publicAssetUrl(DEMO_DOCUMENT_PATHS[productId]),
    openFileDialog: () => {
      inputRef.current?.click();
    },
    inputProps: {
      ref: inputRef,
      type: 'file' as const,
      accept: '.json,.xml,application/json,text/xml,application/xml',
      onChange: handleChange,
    },
    resetDocument: () => {
      setDocument(null);
      setLoadedDocumentName('');
      setError('');
      onReset?.();
    },
  };
}
