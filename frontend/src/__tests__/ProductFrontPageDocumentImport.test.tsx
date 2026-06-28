import { createRef } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ProductFrontPage from '../pages/ProductFrontPage';
import { getProductFront } from '../pages/productFrontData';
import type { ProductDocumentImportControls } from '../pages/ProductFrontPage';

function controls(overrides: Partial<ProductDocumentImportControls> = {}): ProductDocumentImportControls {
  return {
    loadedDocumentName: '',
    error: '',
    exampleUrl: '/demo-documents/shop-manual-sync.json',
    openFileDialog: vi.fn(),
    resetDocument: vi.fn(),
    inputProps: {
      ref: createRef<HTMLInputElement>(),
      type: 'file',
      accept: '.json,.xml,application/json,text/xml,application/xml',
      onChange: vi.fn(),
    },
    ...overrides,
  };
}

describe('ProductFrontPage document import controls', () => {
  it('renders upload controls and example link in source data section', async () => {
    const documentImport = controls();

    render(
      <MemoryRouter>
        <ProductFrontPage product={getProductFront('shop')} documentImport={documentImport} />
      </MemoryRouter>,
    );

    expect(screen.getByText('Ручная синхронизация')).toBeInTheDocument();
    expect(screen.getByText('Скачать пример')).toHaveAttribute('href', '/demo-documents/shop-manual-sync.json');

    fireEvent.click(screen.getByRole('button', { name: 'Загрузить документ' }));
    expect(documentImport.openFileDialog).toHaveBeenCalledTimes(1);
  });

  it('shows loaded document name, reset action, and validation error', async () => {
    const documentImport = controls({
      loadedDocumentName: 'Счет поставщика Восток Фуд #VF-4421',
      error: 'Файл относится к продукту shop, а открыта страница payguard.',
      resetDocument: vi.fn(),
    });

    render(
      <MemoryRouter>
        <ProductFrontPage product={getProductFront('payguard')} documentImport={documentImport} />
      </MemoryRouter>,
    );

    expect(screen.getByText(/Счет поставщика Восток Фуд/)).toBeInTheDocument();
    expect(screen.getByText(/Файл относится к продукту shop/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Сбросить' }));
    expect(documentImport.resetDocument).toHaveBeenCalledTimes(1);
  });
});
