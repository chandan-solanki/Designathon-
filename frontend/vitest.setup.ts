import "@testing-library/jest-dom/vitest";

// jsdom doesn't implement ResizeObserver or matchMedia, both of which the
// base-ui popup primitives (Select/DropdownMenu/Tooltip/Dialog position via
// floating-ui) and next-themes touch as soon as a component mounts — without
// these, any test that renders one of those (even without opening the
// popup) throws "ResizeObserver is not defined".
if (typeof globalThis.ResizeObserver === "undefined") {
  class ResizeObserverMock {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  globalThis.ResizeObserver = ResizeObserverMock as unknown as typeof ResizeObserver;
}

if (typeof window !== "undefined" && !window.matchMedia) {
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia;
}
