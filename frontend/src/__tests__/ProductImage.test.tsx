import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { ProductImage } from '../components/ProductImage';

afterEach(cleanup);

describe('ProductImage', () => {
  it('renders placeholder when src is empty', () => {
    render(<ProductImage src="" alt="x" />);
    expect(screen.getByTestId('product-image-placeholder')).toBeInTheDocument();
    expect(screen.queryByTestId('product-image-img')).not.toBeInTheDocument();
  });

  it('renders placeholder when src is null', () => {
    render(<ProductImage src={null} alt="x" />);
    expect(screen.getByTestId('product-image-placeholder')).toBeInTheDocument();
  });

  it('renders <img> when src is provided', () => {
    render(<ProductImage src="https://example.com/x.jpg" alt="phone" />);
    const img = screen.getByTestId('product-image-img') as HTMLImageElement;
    expect(img).toBeInTheDocument();
    expect(img.alt).toBe('phone');
  });

  it('falls back to placeholder when <img> fires onError', () => {
    render(<ProductImage src="https://broken.invalid/x.jpg" alt="x" />);
    const img = screen.getByTestId('product-image-img');
    fireEvent.error(img);
    expect(screen.getByTestId('product-image-placeholder')).toBeInTheDocument();
    expect(screen.queryByTestId('product-image-img')).not.toBeInTheDocument();
  });

  it('resets error state when src changes', () => {
    const { rerender } = render(<ProductImage src="https://broken.invalid/x.jpg" alt="x" />);
    fireEvent.error(screen.getByTestId('product-image-img'));
    expect(screen.getByTestId('product-image-placeholder')).toBeInTheDocument();

    rerender(<ProductImage src="https://good.example/x.jpg" alt="x" />);
    expect(screen.getByTestId('product-image-img')).toBeInTheDocument();
    expect(screen.queryByTestId('product-image-placeholder')).not.toBeInTheDocument();
  });
});
