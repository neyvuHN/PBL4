/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        noc: {
          canvas: 'var(--noc-canvas)',
          surface: 'var(--noc-surface)',
          panel: 'var(--noc-panel)',
          elevated: 'var(--noc-elevated)',
          node: 'var(--noc-node)',
          input: 'var(--noc-input)',
          text: 'var(--noc-text-primary)',
          secondary: 'var(--noc-text-secondary)',
          muted: 'var(--noc-text-muted)',
          border: 'var(--noc-border-subtle)',
          borderStrong: 'var(--noc-border-strong)',
          accent: 'var(--noc-accent)',
          online: 'var(--noc-online)',
          offline: 'var(--noc-offline)',
          warn: 'var(--noc-warn)',
          steered: 'var(--noc-steered)',
        },
      },
      boxShadow: {
        'node-online': '0 0 0 1px rgba(16, 185, 129, 0.45), 0 8px 24px -8px rgba(16, 185, 129, 0.35)',
        'node-offline': '0 0 0 1px rgba(239, 68, 68, 0.55), 0 8px 24px -8px rgba(239, 68, 68, 0.35)',
        'node-unconfigured': '0 0 0 1px rgba(245, 158, 11, 0.5), 0 8px 24px -8px rgba(245, 158, 11, 0.25)',
      },
    },
  },
  plugins: [],
};
