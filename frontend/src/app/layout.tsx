import './globals.css';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'SDN AI Web NOC — Network Monitoring & Traffic Orchestration',
  description:
    'Truthful OpenFlow network topology visualization, AI throughput forecasting, and topology-agnostic traffic orchestration console.',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased min-h-screen bg-noc-canvas text-noc-text">{children}</body>
    </html>
  );
}
