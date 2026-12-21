const PREFIX = 'qa-workbench';
/** Settings that Streamlit saves under its own names. No other site on this origin uses Streamlit. */
const STREAMLIT_KEYS = /^(?:stActiveTheme|stSidebar|sidebar(?:Width|NavState)$)/;

/** Tells our browser storage from the portfolio's, which shares the same origin. */
export const isOurs = (key: string): boolean => key.startsWith(PREFIX) || STREAMLIT_KEYS.test(key);
