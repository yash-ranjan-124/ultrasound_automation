import '@testing-library/jest-dom/vitest';

// jsdom does not implement object URLs used by blob-backed images.
let objectUrlCount = 0;
Object.defineProperty(URL, 'createObjectURL', {
  value: () => `blob:mock-${++objectUrlCount}`,
  writable: true,
});
Object.defineProperty(URL, 'revokeObjectURL', {
  value: () => undefined,
  writable: true,
});
