import { useEffect, useState } from 'react';

interface Props {
  src: string | null | undefined;
  alt: string;
  placeholderSize?: number;
  imgStyle?: React.CSSProperties;
  containerStyle?: React.CSSProperties;
}

export function ProductImage({ src, alt, placeholderSize = 42, imgStyle, containerStyle }: Props) {
  const [errored, setErrored] = useState(false);

  useEffect(() => {
    setErrored(false);
  }, [src]);

  const showPlaceholder = !src || errored;

  return (
    <div style={containerStyle} data-testid="product-image">
      {showPlaceholder ? (
        <span style={{ fontSize: placeholderSize }} data-testid="product-image-placeholder">
          📦
        </span>
      ) : (
        <img
          src={src as string}
          alt={alt}
          onError={() => setErrored(true)}
          style={imgStyle ?? { maxWidth: '100%', maxHeight: '100%', objectFit: 'contain' }}
          data-testid="product-image-img"
        />
      )}
    </div>
  );
}
