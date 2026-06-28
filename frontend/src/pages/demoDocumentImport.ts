import type { ProductFront } from './productFrontData';

export type ProductDemoDocument = {
  productId: string;
  documentTitle: string;
  fileLabel: string;
  inputSummary: string;
  metrics: ProductFront['metrics'];
  actions: ProductFront['actions'];
  details: unknown;
};

const REQUIRED_TEXT_FIELDS = ['productId', 'documentTitle', 'fileLabel', 'inputSummary'] as const;

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function requireText(value: Record<string, unknown>, field: (typeof REQUIRED_TEXT_FIELDS)[number]) {
  if (typeof value[field] !== 'string' || !value[field]) {
    throw new Error(`В документе не заполнено поле ${field}.`);
  }
}

export function validateDemoDocument(value: unknown): ProductDemoDocument {
  if (!isObject(value)) {
    throw new Error('Документ должен содержать объект с демо-данными.');
  }
  for (const field of REQUIRED_TEXT_FIELDS) {
    requireText(value, field);
  }
  if (!Array.isArray(value.metrics) || value.metrics.length === 0) {
    throw new Error('В документе должен быть непустой список metrics.');
  }
  if (!Array.isArray(value.actions) || value.actions.length === 0) {
    throw new Error('В документе должен быть непустой список actions.');
  }
  if (!isObject(value.details)) {
    throw new Error('В документе должен быть объект details.');
  }
  return value as ProductDemoDocument;
}

function parseXmlDocument(text: string): ProductDemoDocument {
  const parser = new DOMParser();
  const xml = parser.parseFromString(text, 'application/xml');
  const parseError = xml.querySelector('parsererror');
  if (parseError) {
    throw new Error('XML-документ не удалось прочитать. Проверьте структуру файла.');
  }

  const payload = xml.querySelector('payload');
  const payloadText = payload?.textContent?.trim();
  if (!payloadText) {
    throw new Error('XML-документ должен содержать JSON payload внутри тега payload.');
  }

  const document = validateDemoDocument(JSON.parse(payloadText));
  const productId = xml.querySelector('productId')?.textContent?.trim();
  if (productId && productId !== document.productId) {
    throw new Error('productId в XML-обертке не совпадает с payload.');
  }
  return document;
}

export async function parseDemoDocument(file: File): Promise<ProductDemoDocument> {
  const text = await file.text();
  const name = file.name.toLowerCase();
  try {
    if (name.endsWith('.xml') || file.type.includes('xml')) {
      return parseXmlDocument(text);
    }
    return validateDemoDocument(JSON.parse(text));
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new Error('Документ не удалось прочитать как JSON. Проверьте синтаксис файла.');
    }
    throw error;
  }
}

export function ensureDemoDocumentForProduct(document: ProductDemoDocument, productId: string) {
  if (document.productId !== productId) {
    throw new Error(`Файл относится к продукту ${document.productId}, а открыта страница ${productId}.`);
  }
}
