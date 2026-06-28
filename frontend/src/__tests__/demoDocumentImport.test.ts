// @ts-nocheck
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { ensureDemoDocumentForProduct, parseDemoDocument, validateDemoDocument } from '../pages/demoDocumentImport';

const demoDir = resolve(__dirname, '../../public/demo-documents');

function fileFromDemo(name: string, type: string) {
  const content = readFileSync(resolve(demoDir, name), 'utf8');
  return new File([content], name, { type });
}

describe('demo document import', () => {
  it.each([
    ['shop', 'shop-manual-sync.json', 'application/json'],
    ['payguard', 'payguard-manual-sync.json', 'application/json'],
    ['xref', 'xref-manual-sync.json', 'application/json'],
    ['profitguard', 'profitguard-manual-sync.json', 'application/json'],
    ['shop', 'shop-manual-sync.xml', 'application/xml'],
    ['payguard', 'payguard-manual-sync.xml', 'application/xml'],
    ['xref', 'xref-manual-sync.xml', 'application/xml'],
    ['profitguard', 'profitguard-manual-sync.xml', 'application/xml'],
  ])('parses %s demo document %s', async (productId, fileName, type) => {
    const document = await parseDemoDocument(fileFromDemo(fileName, type));

    expect(document.productId).toBe(productId);
    expect(document.metrics.length).toBeGreaterThan(0);
    expect(document.actions.length).toBeGreaterThan(0);
    expect(document.details).toBeTruthy();
  });

  it('rejects a document for another product', async () => {
    const document = await parseDemoDocument(fileFromDemo('shop-manual-sync.json', 'application/json'));

    expect(() => ensureDemoDocumentForProduct(document, 'payguard')).toThrow(/shop/);
  });

  it('rejects broken JSON', async () => {
    const file = new File(['{"productId": "shop"'], 'broken.json', { type: 'application/json' });

    await expect(parseDemoDocument(file)).rejects.toThrow('JSON');
  });

  it('rejects documents without required fields', () => {
    expect(() => validateDemoDocument({ productId: 'shop' })).toThrow('documentTitle');
  });
});
