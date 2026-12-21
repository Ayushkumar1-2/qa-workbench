/** One rule for buttons and boxes that react to touch. Only pages with a form bring it in. */
export const FORM_STYLE_HASH = "'sha256-38RhXrc7EdReTKsOm23ZPOCUgniTUUcjky8QOOrQx6o='";

/** Styles that stlite injects and that never change. Each hash is proven necessary by tests/csp.spec.ts. */
export const STLITE_STYLE_HASHES = [
  // An empty <style>, which Streamlit then fills through the CSSOM.
  "'sha256-47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU='",
  // The fixed stylesheet of stlite's notifications.
  "'sha256-Xo8/tnRnpUxMw05nUf764oT49W2GEbQN9LaX8Wqxuwg='",
  FORM_STYLE_HASH,
];

type Policy = Record<string, string[]>;

const strict: Policy = {
  'default-src': ["'none'"],
  'script-src': ["'self'"],
  'style-src': ["'self'"],
  'img-src': ["'self'"],
  'font-src': ["'self'"],
  'connect-src': ["'self'"],
  'base-uri': ["'none'"],
  'form-action': ["'none'"],
  'object-src': ["'none'"],
};

/** Only the page that runs Python in the browser gets these exceptions. See docs/threat-models/site.md. */
const python: Policy = {
  ...strict,
  'script-src': ["'self'", "'wasm-unsafe-eval'"],
  'style-src': ["'self'", ...STLITE_STYLE_HASHES],
  'worker-src': ["'self'", 'blob:'],
};

/** Static pages also refuse every string-to-HTML and string-to-script conversion. */
const page: Policy = { ...strict, 'require-trusted-types-for': ["'script'"], 'trusted-types': ["'none'"] };

const serialize = (policy: Policy): string =>
  Object.entries(policy)
    .map(([directive, values]) => [directive, ...values].join(' '))
    .join('; ');

export const csp = { page: serialize(page), python: serialize(python) };
