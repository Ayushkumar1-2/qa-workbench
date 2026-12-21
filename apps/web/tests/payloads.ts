/** Hostile text for every place that shows untrusted input. Running any of it sets window.pwned. */
export const XSS = [
  '<script>window.pwned=1</script>',
  '<img src=x onerror="window.pwned=1">',
  '<svg onload="window.pwned=1"></svg>',
  '"><iframe srcdoc="<script>parent.pwned=1</script>"></iframe>',
  '[click](javascript:window.pwned=1)',
  '![x](https://example.com/leak.png)',
  '<a href="javascript:window.pwned=1">click</a>',
  '{{constructor.constructor("window.pwned=1")()}}',
  'https://example.com/login www.example.com/login someone@example.com',
  ':material/home: :streamlit: :smile:',
  '$\\href{javascript:window.pwned=1}{x}$ :red[colour] `code`',
];
