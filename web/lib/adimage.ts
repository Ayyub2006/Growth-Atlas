// Sponsored images are same-origin, content-addressed files. Anything else is refused, never rendered.
export const AD_ASSET_PATTERN = /^\/ad-assets\/[0-9a-f]{64}\.webp$/;
export const isAdAsset = (src: string): boolean => AD_ASSET_PATTERN.test(src);

// The RERA QR is a content-addressed same-origin file too, but the register's own QR may be a png or jpg.
export const QR_ASSET_PATTERN = /^\/ad-assets\/[0-9a-f]{64}\.(webp|png|jpg)$/;
export const isQrAsset = (src: string): boolean => QR_ASSET_PATTERN.test(src);
