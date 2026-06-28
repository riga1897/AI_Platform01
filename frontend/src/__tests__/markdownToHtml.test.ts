import { describe, it, expect } from 'vitest';
import { markdownToHtml } from '../utils/markdownToHtml';

describe('markdownToHtml', () => {
  it('escapes HTML special chars', () => {
    const result = markdownToHtml('<script>alert("xss")</script>');
    expect(result).toContain('&lt;script&gt;');
    expect(result).not.toContain('<script>');
  });

  it('escapes ampersands', () => {
    expect(markdownToHtml('A & B')).toContain('A &amp; B');
  });

  it('renders **bold** as <strong>', () => {
    expect(markdownToHtml('**Смартфон Galaxy Pro**')).toContain('<strong>Смартфон Galaxy Pro</strong>');
  });

  it('renders *italic* as <em>', () => {
    expect(markdownToHtml('*курсив*')).toContain('<em>курсив</em>');
  });

  it('renders ***bold+italic*** as <strong><em>', () => {
    const result = markdownToHtml('***важно***');
    expect(result).toContain('<strong><em>важно</em></strong>');
  });

  it('renders `code` as <code>', () => {
    expect(markdownToHtml('`python`')).toContain('<code>python</code>');
  });

  it('renders unordered list with -', () => {
    const result = markdownToHtml('- один\n- два');
    expect(result).toContain('<ul>');
    expect(result).toContain('<li>один</li>');
    expect(result).toContain('<li>два</li>');
    expect(result).toContain('</ul>');
  });

  it('renders unordered list with bullet •', () => {
    const result = markdownToHtml('• пункт');
    expect(result).toContain('<ul>');
    expect(result).toContain('<li>пункт</li>');
  });

  it('renders ordered list with 1.', () => {
    const result = markdownToHtml('1. первый\n2. второй');
    expect(result).toContain('<ol>');
    expect(result).toContain('<li>первый</li>');
    expect(result).toContain('<li>второй</li>');
    expect(result).toContain('</ol>');
  });

  it('renders ordered list with 1)', () => {
    const result = markdownToHtml('1) пункт');
    expect(result).toContain('<ol>');
    expect(result).toContain('<li>пункт</li>');
  });

  it('closes ul before starting ol', () => {
    const result = markdownToHtml('- элемент\n1. первый');
    expect(result).toContain('</ul>');
    expect(result).toContain('<ol>');
  });

  it('closes ol before starting ul', () => {
    const result = markdownToHtml('1. первый\n- элемент');
    expect(result).toContain('</ol>');
    expect(result).toContain('<ul>');
  });

  it('converts blank line to <br>', () => {
    const result = markdownToHtml('строка\n\nследующая');
    expect(result).toContain('<br>');
  });

  it('collapses multiple blank lines into single <br>', () => {
    const result = markdownToHtml('a\n\n\n\nb');
    const brCount = (result.match(/<br>/g) ?? []).length;
    expect(brCount).toBe(1);
  });

  it('returns plain text unchanged (no markdown)', () => {
    const result = markdownToHtml('Просто текст');
    expect(result).toContain('Просто текст');
  });

  it('closes list at end of input', () => {
    const result = markdownToHtml('- один');
    expect(result).toContain('</ul>');
  });

  it('applies inline formatting inside list items', () => {
    const result = markdownToHtml('- **жирный** элемент');
    expect(result).toContain('<strong>жирный</strong>');
  });

  it('real AI response: product list with **name**: description', () => {
    const input = '**Смартфон Galaxy Pro**: Высококлассный смартфон.\n**Ноутбук UltraBook**: Производительный ноутбук.';
    const result = markdownToHtml(input);
    expect(result).toContain('<strong>Смартфон Galaxy Pro</strong>');
    expect(result).not.toContain('**');
  });
});
