import './globals.css';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'PBL4 - AI Network Traffic Monitoring & Auto-Orchestration System',
  description: 'Hệ thống giám sát lưu lượng và tự động điều phối tài nguyên mạng dựa trên dự đoán bằng AI',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi">
      <body className="antialiased min-h-screen transition-colors duration-300">
        <div className="max-w-7xl mx-auto p-4 md:p-6">
          {children}
        </div>
      </body>
    </html>
  );
}
